# Security policy

## Reporting a problem
Report security problems privately through GitHub: the repository's **Security** tab › **Report a vulnerability**
(private vulnerability reporting). Please do not open a public issue for them.

Include what you did, what happened, the version (`moodle-app --version`) and your platform. You will get an answer once the
report has been read; there is no fixed response time, as this is a volunteer project.

## Supported versions
Only the latest release gets fixes.

## Scope
In scope: the app and its HTTP interface, file handling in the study folder, credential storage, the Docker setup in this
repository. Out of scope: Moodle itself, model or voice providers, and problems that need someone who already controls your
user account.

How data moves and what protects it is described in [docs/DATA-FLOW.md](docs/DATA-FLOW.md).
