# backend/

This directory will contain the **Spring Boot** backend application.

**Owner**: P1.

**Status**: Empty — to be initialized in Phase 1.

## Setup (Phase 1)

Use Spring Initializr or the IDE to generate a project with:
- Spring Web
- Spring Data JPA (or MongoDB, TBD)
- Spring Boot Actuator (for `/actuator/health`)

```bash
# After generation:
cd backend
./mvnw spring-boot:run
```

**First deliverable**: `GET /api/health → 200 OK`

## Key configuration (Phase 1)

`src/main/resources/application.yml` should include:

```yaml
server:
  port: 8080   # TODO: CONFIRM WITH TEAM

ai-service:
  base-url: http://localhost:8000  # TODO: CONFIRM WITH TEAM
```
