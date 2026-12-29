# Changelog

## [1.5.0] - 2026-12-29
### Changed
- **New base version:** AIForms is now based on a much newer version of its form engine, with about eleven months of improvements and accessibility changes. Test your forms before using it in production.
- **Python 3.14 runtime:** Deployment images that reference the old `local3.12` environment must use `local3.14` or remove an unused activation step.
- **Action links now expire:** Links created by a form to run an action (for example, links sent by email or text message) stop working after 24 hours by default. The time can be changed in the configuration with `action lifetime`.

### Fixed
- **Package builds in CodeBuild:** Source extraction and Debian package creation now use a compatible GNU tar when the build environment does not support `openat2`.
- **Failed image builds:** The base image pipeline no longer tries to push missing Docker tags after a failed build. Stable-version metadata is updated only after the image tags are published.

### Security
- **Updated components with known vulnerabilities:** The system, the diagram generator, the text processing library and several components used for audio, video, images, caching and text recognition were updated.

## [1.4.1] - 2026-12-22
### Security
- **Updated components with known vulnerabilities:** The system packages, the diagram generator (Mermaid) and several Python libraries, including the image library (Pillow), were updated. There is nothing new to configure.

## [1.4.0] - 2026-12-18
### Added
- **Update guide:** A step-by-step guide explains how to update from 1.3.1: what to prepare, which changes to make in the infrastructure repository, which settings of the load balancer to check by hand, and how to verify that it works.

### Changed
- **One version for the shared Redis and the single scheduled jobs:** This version brings together 1.3.2 (shared Redis), 1.3.3 (scheduled jobs run on a single replica) and 1.3.4 (lighter replicas that do not run them). The application itself is the same as in 1.3.4, so there is nothing new to configure if you already run it.

## [1.3.4] - 2026-12-17
### Changed
- **Lighter scheduled jobs on replicas that do not run them:** The replicas that lose the "run once" lock of the scheduled jobs now exit right away instead of loading the whole application first. This avoids spending memory (and risking an unresponsive replica) when several jobs are started at the same time.

## [1.3.3] - 2026-12-16
### Fixed
- **Scheduled jobs run once, not once per replica:** When several replicas share the same Redis (`REDIS_URL`), the hourly, daily, weekly and monthly scheduled jobs of the interviews, the cleanup of old interviews and inactive users, the session cleanup and the daily backups were all run by every replica at the same time. Now only one replica runs each of them per period. Without a shared Redis nothing changes.

## [1.3.2] - 2026-12-16
### Added
- **Shared Redis for several replicas:** A new `REDIS_URL` variable points the application to a shared Redis server, such as Amazon ElastiCache, instead of the Redis that each container starts on its own. With it, sessions, interview data and background task results are shared, so a user keeps their session whichever replica answers. Without the variable nothing changes. Use the `rediss://` form (with two `s`) when the server requires an encrypted connection.

## [1.3.1] - 2026-11-27
### Added
- **Your own settings in a `config.yml` file:** Each deployment can now keep its own settings in a `config.yml` file in its infrastructure repository, for example how people sign in, how long a session lasts, the time zone, or the short links of its forms. The file only needs the settings that are not already controlled by variables, so nothing has to be repeated.

### Changed
- **Clear errors for that file:** If it contains a setting that is already controlled by a variable or a secret, the application refuses to start and says which one, so that passwords do not end up in the repository by mistake.

## [1.3.0] - 2026-11-26
### Changed
- **Safer handling of passwords and keys:** Sensitive information (the database password, the login secret, the application key and the initial administrator password) is no longer written in the configuration files or stored inside the application image. It is now kept in AWS Secrets Manager and read only when the application starts.
- **Safer startup:** If a required secret is missing or cannot be read, the application now refuses to start instead of starting with a placeholder password.
- **Safer backups:** The daily backup no longer saves a copy of the configuration, which contains credentials, in the shared storage. Copies saved by earlier versions are deleted when the application starts.
- **Update required:** Updating from 1.2.x needs three secrets and one permission to be created before deploying. Follow the "Update to v1.3" guide in the Houndoc Migration / Update Manual.

### Fixed
- **Invalid default setting:** The default value for the allowed external domains was not valid and could stop the application from starting when no value was set.

### Removed
- A leftover configuration file that contained a login secret.

### Added
- An example configuration file and clearer setup instructions in the README.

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
