# Project Code Structure & Quality Principles

General principles for all contributors. The rules specific to this project, such as paging, time, races and database functions, are in [Architecture](docs/architecture.md#rules-for-writing-code-here); where the two differ, that page wins. Always follow these principles to ensure a maintainable, scalable, and high-quality codebase.

## 1. Separation of Concerns
- Keep business logic, data access, and presentation layers strictly separated.
- Each module or file should have a single responsibility.
- Avoid mixing unrelated logic in the same file or function.

## 2. Modularity & Reusability
- Organize code into logical modules (e.g., routes, controllers, services, models, utils).
- Write small, focused functions and classes that do one thing well.
- Reuse code by creating utility functions or shared modules.

## 3. Readability & Understandability
- Use clear, descriptive names for files, functions, variables, and classes.
- Write self-explanatory code; use comments to clarify complex logic.
- Structure files and folders logically (e.g., `routes/`, `services/`, `models/`, `tests/`).
- Avoid deep nesting and long files; split code as needed.

## 4. Documentation
- Document all public APIs, endpoints, and modules.
- Use docstrings and comments to explain the purpose and usage of functions and classes.
- Maintain a clear and up-to-date README and other project documentation.

## 5. Software Design Best Practices
- Apply established design patterns where appropriate (e.g., MVC, Repository, Service Layer).
- Use dependency injection and inversion of control for flexibility and testability.
- Avoid hardcoding values; use configuration files or environment variables.
- Handle errors and exceptions gracefully; never expose sensitive information.

## 6. Code Quality & Consistency
- Enforce consistent code style and formatting (use linters and formatters).
- Follow language and framework conventions.
- Avoid code duplication; refactor repeated logic.
- Write unit, integration, and end-to-end tests for critical logic.
- Use version control (e.g., Git) with clear commit messages.

## 7. Security & Privacy
- Validate and sanitize all user input.
- Use secure authentication and authorization mechanisms.
- Store sensitive data securely; never commit secrets to version control.
- Follow best practices for data privacy and protection.

## 8. Collaboration & Review
- Use pull requests and code reviews for all changes.
- Provide constructive feedback and be open to suggestions.
- Keep communication clear and respectful.

## 9. Continuous Improvement
- Regularly review and refactor code to maintain quality.
- Stay updated with new best practices and technologies.
- Encourage learning and knowledge sharing within the team.

---

**Always refer to this guide before writing, reviewing, or refactoring code. Quality and clarity are the foundation of a successful project.**
