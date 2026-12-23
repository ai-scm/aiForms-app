# pylint: disable=unused-import
# ruff: noqa: F401
import base64
import json
import pickle
import re
import time
import requests
from Crypto.PublicKey import RSA
from flask import abort, flash, current_app, redirect, request, session
from flask_login import current_user, login_user
from sqlalchemy import select
from docassemble.base.language.words import word
from docassemble.base.logger import logmessage
from docassemble.webapp.config import daconfig
from docassemble.webapp.daredis import r, r_store
from docassemble.webapp.app_object import flaskapp as app
from docassemble.webapp.extensions import csrf
from docassemble.webapp.extensions import db
from docassemble.webapp.interview.helpers import (
    sub_temp_user_dict_key,
    sub_temp_other,
    substitute_secret,
    save_user_dict_key,
)
from docassemble.webapp.sessions import update_session, get_session
from docassemble.webapp.users.helpers import update_last_login
from docassemble.webapp.users.models import UserModel, Role
from docassemble.webapp.utils.helpers import verify_email, MD5Hash, pad_to_16
from docassemble.webapp.utils.hooks import url_for
from .blueprint import auth_bp
from .oauth import OAuthSignIn

if app.config.get('USE_GOOGLE_LOGIN'):
    from . import google
if app.config.get('USE_FACEBOOK_LOGIN'):
    from . import facebook
if app.config.get('USE_ZITADEL_LOGIN'):
    from . import zitadel
if app.config.get('USE_AUTH0_LOGIN'):
    from . import auth0
if app.config.get('USE_KEYCLOAK_LOGIN'):
    from . import keycloak
if app.config.get('USE_AUTHENTIK_LOGIN'):
    from . import authentik
if app.config.get('USE_AZURE_LOGIN'):
    from . import azure
if app.config.get('USE_MINIORANGE_LOGIN'):
    from . import miniorange

@auth_bp.route('/authorize/<provider>', methods=['POST', 'GET'])
@csrf.exempt
def oauth_authorize(provider):
    if not current_user.is_anonymous:
        return redirect(current_app.user_manager.make_safe_url_function(request.args.get('next', url_for('admin.interview_list', from_login='1'))))
    oauth = OAuthSignIn.get_provider(provider)
    next_url = current_app.user_manager.make_safe_url_function(request.args.get('next', ''))
    if next_url:
        session['next'] = next_url
    return oauth.authorize()


@auth_bp.route('/callback/<provider>', methods=['POST', 'GET'])
@csrf.exempt
def oauth_callback(provider):
    if not current_user.is_anonymous:
        return redirect(url_for('admin.interview_list', from_login='1'))
    if request.method == 'POST' and provider != 'google':
        return ('The method is not allowed for the requested URL.', 405)
    # for argument in request.args:
    #     logmessage("argument " + str(argument) + " is " + str(request.args[argument]))
    try:
        oauth = OAuthSignIn.get_provider(provider)
    except KeyError:
        abort(404)
    if not oauth.enabled():
        abort(404)
    social_id, username, email, name_data = oauth.callback()
    if not verify_email(email):
        flash(word('E-mail addresses with this domain are not authorized to register for accounts on this system.'), 'error')
        return redirect(url_for('user.login'))
    if social_id is None:
        flash(word('Authentication failed.'), 'error')
        return redirect(url_for('admin.interview_list', from_login='1'))
    user = db.session.execute(select(UserModel).options(db.joinedload(UserModel.roles)).filter_by(social_id=social_id)).scalar()
    if not user:
        user = db.session.execute(select(UserModel).options(db.joinedload(UserModel.roles)).where(UserModel.email.ilike(email))).scalar()
        if user and not user.social_id.startswith('local') and not daconfig.get('allow external auth with multiple methods', False) and social_id.split('$')[0] != user.social_id.split('$')[0]:
            flash(word('There is already an account on the system with the e-mail address') + " " + str(email) + ".  " + word("Please log in to that account."), 'error')
            return redirect(url_for('user.login'))
    if user and user.social_id is not None and user.social_id.startswith('local') and not daconfig.get('allow external auth to bypass local auth', False):
        flash(word('There is already a username and password on this system with the e-mail address') + " " + str(email) + ".  " + word("Please log in."), 'error')
        return redirect(url_for('user.login'))
    if not user:
        user = UserModel(social_id=social_id, nickname=username, email=email, active=True)
        if 'first_name' in name_data and 'last_name' in name_data and name_data['first_name'] is not None and name_data['last_name'] is not None:
            user.first_name = name_data['first_name']
            user.last_name = name_data['last_name']
        elif 'name' in name_data and name_data['name'] is not None and ' ' in name_data['name']:
            user.first_name = re.sub(r' .*', '', name_data['name'])
            user.last_name = re.sub(r'.* ', '', name_data['name'])
        if 'language' in name_data and name_data['language']:
            user.language = name_data['language']
        db.session.add(user)
        db.session.commit()
    # Synchronize Keycloak roles with docassemble roles on every login (new or existing user)
    if 'keycloak_roles' in name_data and provider == 'keycloak' and daconfig.get('oauth', {}).get('keycloak', {}).get('sync roles', True):
        try:
            kc_roles = name_data['keycloak_roles']
            # Filter out Keycloak internal roles that should not be mapped
            kc_internal = {'uma_authorization', 'offline_access', 'default-roles-master', 'uma_protection', 'create-realm'}
            kc_roles_filtered = [r for r in kc_roles if r not in kc_internal]
            # Map Keycloak role names to docassemble role names (configurable mapping)
            role_mapping = daconfig.get('oauth', {}).get('keycloak', {}).get('role mapping', {})
            mapped_roles = set()
            for kc_role in kc_roles_filtered:
                if kc_role in role_mapping:
                    mapped_roles.add(role_mapping[kc_role])
                else:
                    mapped_roles.add(kc_role)
            # Get the user's current roles for comparison
            current_roles = set(role.name for role in user.roles)
            # Only update if roles have changed
            if current_roles != mapped_roles:
                removed_roles = current_roles - mapped_roles
                added_roles = mapped_roles - current_roles
                logmessage("keycloak: role change detected for user " + str(email) +
                           " | previous: " + str(sorted(current_roles)) +
                           " | new: " + str(sorted(mapped_roles)) +
                           " | added: " + str(sorted(added_roles)) +
                           " | removed: " + str(sorted(removed_roles)))
                # Clear existing roles and apply the latest Keycloak roles
                user.roles = []
                for role_name in mapped_roles:
                    da_role = db.session.execute(select(Role).where(Role.name == role_name)).scalar()
                    if da_role is None:
                        da_role = Role(name=role_name)
                        db.session.add(da_role)
                        db.session.flush()
                    user.roles.append(da_role)
                # Also update social_id if the user was previously local
                if user.social_id and user.social_id.startswith('local'):
                    user.social_id = social_id
                db.session.commit()
            else:
                logmessage("keycloak: roles unchanged for user " + str(email) + ": " + str(sorted(current_roles)))
        except Exception as e:
            logmessage("keycloak: error syncing roles: " + str(e))
    session["_flashes"] = []
    login_user(user, remember=False)
    update_last_login(user)
    if 'i' in session:  # TEMPORARY
        get_session(session['i'])
    to_convert = []
    if 'tempuser' in session:
        to_convert.extend(sub_temp_user_dict_key(session['tempuser'], user.id))
    if 'sessions' in session:
        for filename, info in session['sessions'].items():
            if (filename, info['uid']) not in to_convert:
                to_convert.append((filename, info['uid']))
                save_user_dict_key(info['uid'], filename, priors=True, user=user)
                update_session(filename, key_logged=True)
    # logmessage("oauth_callback: calling substitute_secret")
    secret = substitute_secret(str(request.cookies.get('secret', None)), pad_to_16(MD5Hash(data=social_id).hexdigest()), to_convert=to_convert)
    sub_temp_other(user)
    if 'next' in session:
        the_url = session['next']
        del session['next']
        response = redirect(the_url)
    else:
        response = redirect(url_for('admin.interview_list', from_login='1'))
    response.set_cookie('secret', secret, httponly=True, secure=current_app.config['SESSION_COOKIE_SECURE'], samesite=current_app.config['SESSION_COOKIE_SAMESITE'])
    return response


@auth_bp.route('/backchannel-logout/keycloak', methods=['POST'])
@csrf.exempt
def keycloak_backchannel_logout():
    if not app.config.get('USE_KEYCLOAK_LOGIN'):
        abort(404)
    keycloak_config = daconfig.get('oauth', {}).get('keycloak', {})
    if not keycloak_config:
        abort(404)
    logout_token = request.form.get('logout_token')
    if not logout_token:
        logmessage('keycloak_backchannel_logout: missing logout_token')
        return ('', 400)

    def _b64decode(s):
        remainder = len(s) % 4
        if remainder:
            s += '=' * (4 - remainder)
        return base64.urlsafe_b64decode(s)

    try:
        parts = logout_token.split('.')
        if len(parts) != 3:
            logmessage('keycloak_backchannel_logout: invalid JWT format')
            return ('', 400)
        header = json.loads(_b64decode(parts[0]).decode('utf-8'))
        payload = json.loads(_b64decode(parts[1]).decode('utf-8'))
    except Exception as e:
        logmessage('keycloak_backchannel_logout: failed to decode token: ' + str(e))
        return ('', 400)

    # Validate issuer
    protocol = keycloak_config.get('protocol', 'https://')
    if not protocol.endswith('://'):
        protocol += '://'
    realm = keycloak_config.get('realm', '')
    domain = keycloak_config.get('domain', '')
    expected_issuer = protocol + domain + '/realms/' + realm
    if payload.get('iss') != expected_issuer:
        logmessage('keycloak_backchannel_logout: invalid issuer: ' + str(payload.get('iss')))
        return ('', 400)

    # Validate audience
    aud = payload.get('aud', [])
    if isinstance(aud, str):
        aud = [aud]
    if keycloak_config.get('id') not in aud:
        logmessage('keycloak_backchannel_logout: invalid audience')
        return ('', 400)

    # Validate events claim (OIDC Back-Channel Logout spec)
    if 'http://schemas.openid.net/event/backchannel-logout' not in payload.get('events', {}):
        logmessage('keycloak_backchannel_logout: missing backchannel-logout event claim')
        return ('', 400)

    # Logout tokens must not contain nonce (per spec)
    if 'nonce' in payload:
        logmessage('keycloak_backchannel_logout: logout_token must not contain nonce')
        return ('', 400)

    # Validate token age (iat must be within 5 minutes)
    iat = payload.get('iat', 0)
    if time.time() - iat > 300:
        logmessage('keycloak_backchannel_logout: token too old')
        return ('', 400)

    # Verify JWT signature using Keycloak JWKS (RS256)
    alg = header.get('alg', 'RS256')
    if alg == 'RS256':
        try:
            from Crypto.Signature import pkcs1_15
            from Crypto.Hash import SHA256 as CryptoSHA256
            jwks_url = expected_issuer + '/protocol/openid-connect/certs'
            cache_key = ('da:keycloak:jwks:' + realm).encode()
            jwks_data = r.get(cache_key)
            if jwks_data:
                jwks = json.loads(jwks_data.decode('utf-8'))
            else:
                jwks_response = requests.get(jwks_url, timeout=10)
                jwks_response.raise_for_status()
                jwks = jwks_response.json()
                r.set(cache_key, json.dumps(jwks), ex=3600)
            kid = header.get('kid')
            rsa_key = None
            for jwk in jwks.get('keys', []):
                if jwk.get('kty') == 'RSA' and (kid is None or jwk.get('kid') == kid):
                    n = int.from_bytes(_b64decode(jwk['n']), 'big')
                    e = int.from_bytes(_b64decode(jwk['e']), 'big')
                    rsa_key = RSA.construct((n, e))
                    break
            if rsa_key is None:
                logmessage('keycloak_backchannel_logout: no matching key found in JWKS')
                return ('', 400)
            message = (parts[0] + '.' + parts[1]).encode('utf-8')
            signature = _b64decode(parts[2])
            h = CryptoSHA256.new(message)
            pkcs1_15.new(rsa_key).verify(h, signature)
        except Exception as e:
            logmessage('keycloak_backchannel_logout: signature verification failed: ' + str(e))
            return ('', 400)
    else:
        logmessage('keycloak_backchannel_logout: unsupported algorithm: ' + str(alg))
        return ('', 400)

    # Get subject
    sub = payload.get('sub')
    if not sub:
        logmessage('keycloak_backchannel_logout: missing sub claim')
        return ('', 400)

    social_id = 'keycloak$' + str(sub)
    user = db.session.execute(select(UserModel).filter_by(social_id=social_id)).scalar()
    if not user:
        logmessage('keycloak_backchannel_logout: no user found for sub ' + str(sub))
        return ('', 200)

    user_id_str = str(user.id)
    sessions_deleted = 0
    try:
        for raw_key in r_store.scan_iter():
            try:
                raw_value = r_store.get(raw_key)
                if raw_value is None:
                    continue
                try:
                    session_dict = json.loads(raw_value.decode('utf-8'))
                except Exception:
                    try:
                        session_dict = pickle.loads(raw_value)
                    except Exception:
                        continue
                if str(session_dict.get('_user_id', '')) == user_id_str:
                    r_store.delete(raw_key)
                    sessions_deleted += 1
            except Exception:
                pass
    except Exception as e:
        logmessage('keycloak_backchannel_logout: error scanning sessions: ' + str(e))

    logmessage('keycloak_backchannel_logout: user ' + str(user.email) + ' logged out, ' + str(sessions_deleted) + ' sessions deleted')
    return ('', 200)
