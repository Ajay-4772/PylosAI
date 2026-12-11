# Security Policy

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, report security issues privately to the maintainers with:
- Description of the vulnerability and potential impact
- Steps to reproduce or proof of concept
- Any suggested remediation

We will acknowledge receipt within 48 hours and coordinate a fix and disclosure timeline.

## Security Practices

- API keys and provider credentials are never logged or stored in plaintext.
- All configuration secrets are injected via environment variables or secret managers.
