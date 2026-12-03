# Implementation plan: server-supplied skills scenario

- [x] 1. Implement the skills fixture server
  - [x] 1.1 Create `fixtures/skills_server.py` with the `SkillsExtension` (`skills/list`, `skills/get`, skill resource)
  - [x] 1.2 Add the read-only `get_status` tool and an argparse `main()`
  - [x] 1.3 Register the `wiretrace-skills-fixture` console script
- [x] 2. Test the fixture with the official SDK client
  - [x] 2.1 Extension declared in capabilities; list, get and read round-trip with matching digest and size
  - [x] 2.2 Unknown URI on `skills/get` returns an error
- [x] 3. Add the `skills-discovery` scenario to `examples/catalog/scenarios.json`
