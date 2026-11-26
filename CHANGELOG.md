# Changelog

## [1.3.0-dev.1] - 2026-11-26
### Changed
- **Secrets in AWS Secrets Manager:** `build_config.py` now reads sensitive values (database credentials, Keycloak client secret, app secret key and initial admin password) from three Secrets Manager secrets, referenced by ARN in the `.env`. It no longer exports the `.env` to the process environment, fails if a sensitive value is missing instead of falling back to `changeme`, validates the generated YAML and writes `config.yml` with `0600` permissions.
- **Template:** removed insecure defaults from sensitive placeholders; quoted the `CROSS_SITE_DOMAINS` default (`*` was invalid YAML).
- **Docker image:** `boto3` installed in the system Python; `.dockerignore` and `.gitignore` now exclude `.env*`, `docker-config/` and key files.
- **Container startup:** the image `CMD` is now `Docker/aiforms-start.sh`. When `/tmp/.env` exists it generates `config.yml` at startup (owner `www-data`, mode `0600`) from Secrets Manager, removes any stale `backup/config.yml` and then starts `supervisord`. If a secret is missing the container does not start.
- **Backups:** the daily cron no longer copies `config.yml` to the backup volume, so credentials are not persisted there.
- **`build_config.py`:** new optional `CONFIG_OUTPUT` and `CONFIG_OWNER` environment variables.

### Removed
- `docker-config/config.yml`, which contained a Keycloak client secret.

### Added
- `.env.example` and configuration documentation in the README.

## [1.2.4] - 2026-06-03
### Changed
- **Device ID cookie configuration:** Removed the device ID cookie days configuration in favor of a simplified setup.

## [1.2.3] - 2026-06-03
### Added
- **Logging:** Added logging of the `DEVICE_ID_COOKIE_DAYS` value for improved observability.

## [1.2.2] - 2026-06-02
### Added
- **Configurable device ID cookie:** Made the device ID cookie expiration configurable via `config.yml`.

## [1.2.1] - 2026-05-21
### Added
- **Keycloak backchannel logout:** Implemented the Keycloak backchannel logout endpoint.

## [1.2.0] - 2026-04-07
### Changed
- **Template update:** Update config files on infrastructure repository to reflect changes in the config template, ensuring consistency across environments.

## Fixed
- **Empty config handling:** Implemented logic to handle empty configuration values gracefully, preventing potential runtime errors and improving overall stability.

## [1.1.0] - 2026-03-16

### Added
- **UI Customization:** Updated the Keycloak login button template to display "Iniciar Sesion con Houndoc" and properly render the Houndoc logo instead of default Provider elements.
- **Docker Build Tuning:** Ensured static assets are copied to exactly where they are needed at Docker build context time.

## [1.0.0] - 2025-12-29

### Added
- **Initial Project Setup:** Configured the initial project with a Docker image to provide a flexible and configurable baseline environment.
