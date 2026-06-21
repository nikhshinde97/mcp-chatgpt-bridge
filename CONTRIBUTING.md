# Contributing

## Getting Started

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/your-feature-name`
3. Make your changes
4. Test manually — run the server and verify tools work in Claude Desktop
5. Commit with a clear message: `git commit -m "feat: describe what changed"`
6. Push and open a Pull Request against `main`

## Pull Request Requirements

- PR must have a clear title and description
- At least 1 reviewer approval required before merge
- All CI checks must pass
- No secrets or credentials in code or commit history
- Update `README.md` if you add or change tools or configuration

## Code Style

- Python: follow PEP 8, use type hints where practical
- TypeScript: follow existing patterns in the codebase
- Keep functions small and focused
- No commented-out code

## Reporting Bugs

Open a GitHub Issue with:
- What you expected to happen
- What actually happened
- Steps to reproduce
- Python/Node version, OS

## Security Issues

See [SECURITY.md](./SECURITY.md) — do not open public issues for vulnerabilities.