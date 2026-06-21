# Security Policy

## Supported Versions

Only the latest version on the `main` branch is actively maintained.

## Reporting a Vulnerability

**Do not open a public GitHub issue for security vulnerabilities.**

Please report vulnerabilities by emailing the repository owner directly (see CODEOWNERS).

Include:
- Description of the vulnerability
- Steps to reproduce
- Potential impact
- Suggested fix (if any)

You will receive a response within 5 business days. If the issue is confirmed, a fix will be released as soon as possible.

## Security Best Practices for Users

- Never commit real credentials — use `.env.example` as a template and keep your `.env` out of Git
- Rotate any API keys or tokens immediately if they are accidentally exposed
- Enable GitHub secret scanning and push protection on your fork
- Keep dependencies up to date (enable Dependabot alerts)