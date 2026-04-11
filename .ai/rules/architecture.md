# Architecture Boundary Rules

## Import Rules (must fix if violated)

domain/ files — allowed imports:

- Standard library only (dataclasses, enum, typing, uuid, json, datetime)
- Other modules within domain/

domain/ files — forbidden imports:

- Any module from ports/, use_cases/, adapters/
- External libraries (aiosqlite, redis, fastapi, etc.)

use_cases/ files — allowed imports:

- domain/ modules
- ports/ modules (ABC interfaces)

use_cases/ files — forbidden imports:

- Any module from adapters/
- Direct external library imports

ports/ files — allowed imports:

- Standard library (abc, typing)
- domain/ modules

adapters/ files — allowed imports:

- Everything (including external libraries)

## Creating New Files

- Always place in the correct layer directory
- SQL, HTTP, filesystem, and other technology-specific code goes in adapters/ only
- Business rules (state transitions, validation, etc.) go in domain/ only
