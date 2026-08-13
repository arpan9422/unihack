# PRISM Supabase Database Setup

## 1. Architecture

Supabase provides the managed PostgreSQL database.

``` text
Next.js
   |
   v
Spring Boot
   |
 JDBC/JPA
   |
   v
Supabase PostgreSQL
```

The frontend must not directly modify PRISM database tables.

## 2. Create the Supabase project

1.  Open the Supabase dashboard.
2.  Create a new project.
3.  Use a name such as `prism-product-intelligence`.
4.  Set a strong database password.
5.  Select a nearby/appropriate region.
6.  Wait for the project/database to finish provisioning.
7.  Open the project `Connect` panel.

Keep the database password secret.

## 3. Connection mode

For a persistent Spring Boot backend: - use the direct connection when
the runtime can reach Supabase over IPv6; - otherwise use Supabase
Shared Pooler session mode.

Supabase documents direct PostgreSQL connections on port 5432 and Shared
Pooler session mode on port 5432. Transaction mode uses port 6543 and is
intended for short-lived/serverless connection patterns.

Do not copy a host/username from an example. Always use the values
displayed by the project's Connect panel.

## 4. Environment variables

Create a local `.env` or configure IntelliJ environment variables:

``` text
DATABASE_URL=jdbc:postgresql://YOUR_HOST:5432/postgres?sslmode=require
DATABASE_USERNAME=YOUR_USERNAME
DATABASE_PASSWORD=YOUR_PASSWORD

AI_BACKEND_URL=http://localhost:8000
AI_CALLBACK_SECRET=change-me

S3_BUCKET=your-bucket
AWS_REGION=your-region
```

Do not commit `.env`.

Add it to `.gitignore`.

## 5. Spring configuration

Use:

``` yaml
spring:
  datasource:
    url: ${DATABASE_URL}
    username: ${DATABASE_USERNAME}
    password: ${DATABASE_PASSWORD}

  jpa:
    hibernate:
      ddl-auto: validate

  flyway:
    enabled: true
```

Spring Boot reads datasource properties from `spring.datasource.*`.

## 6. Maven PostgreSQL driver

Include the PostgreSQL JDBC driver:

``` xml
<dependency>
    <groupId>org.postgresql</groupId>
    <artifactId>postgresql</artifactId>
    <scope>runtime</scope>
</dependency>
```

Prefer the version managed by the selected Spring Boot BOM.

## 7. Flyway

Flyway owns the schema.

Use:

``` text
src/main/resources/db/migration/
```

with:

``` text
V1__create_extensions.sql
V2__create_enum_types.sql
V3__create_users.sql
V4__create_organizations.sql
V5__create_organization_members.sql
V6__create_projects.sql
V7__create_products.sql
V8__create_jobs.sql
V9__create_job_events.sql
V10__create_sources.sql
V11__create_documents.sql
V12__create_product_attributes.sql
V13__create_attribute_evidence.sql
V14__create_conflicts.sql
V15__create_conflict_candidates.sql
V16__create_reports.sql
V17__create_indexes.sql
V18__add_product_current_job_fk.sql
```

The last migration is useful because
`products.current_job_id -> jobs.id` and
`jobs.product_id -> products.id` form a circular dependency.

## 8. JPA schema policy

Use:

``` yaml
spring:
  jpa:
    hibernate:
      ddl-auto: validate
```

Do not use `create`, `create-drop`, or `update`.

The repository's Flyway migrations are the source of truth for schema
changes.

## 9. First database test

After configuring credentials:

1.  Start Spring Boot.
2.  Confirm Flyway runs.
3.  Confirm JPA validation succeeds.
4.  Open Supabase Table Editor.
5.  Confirm tables exist.
6.  Call `/actuator/health`.
7.  Create a temporary test organization/project/product through Spring
    Boot.
8.  Confirm those rows appear in Supabase.

## 10. SSL

Use SSL for the PostgreSQL connection.

For a basic configuration:

``` text
?sslmode=require
```

For stronger verification, Supabase documents `verify-full` with the
appropriate Supabase CA certificate.

## 11. RLS decision

This architecture has Spring Boot between the frontend and PostgreSQL.

Therefore the primary authorization boundary is Spring Security +
organization membership.

Do not expose the PRISM tables directly through Supabase Data APIs
unless the team intentionally chooses that architecture.

If direct Supabase APIs are later exposed, enable appropriate Row Level
Security policies before exposing tables.

## 12. Supabase CLI

The Supabase CLI is optional.

Do not introduce it simply to connect Spring Boot to PostgreSQL.

If the team later wants Supabase-specific local database tooling, it can
initialize a `supabase/` directory and pull/push database migrations as
appropriate.

Flyway can remain the application's schema migration mechanism.

## 13. Troubleshooting

### Password authentication failed

Recheck database username/password from Supabase Connect.

### Connection refused

Check project status, host, port, connection mode and network.

### IPv6 problem

Use the Shared Pooler session connection when the environment is
IPv4-only.

### SSL error

Check SSL mode and CA certificate configuration.

### Flyway validation error

Never modify an already-applied migration. Create a new migration.

### Hibernate validation error

Compare entity mappings with PostgreSQL columns, types, nullability,
enums and foreign keys.

## 14. Final boundary

``` text
Frontend
   |
   | HTTPS
   v
Spring Boot
   |
   | JDBC/JPA
   v
Supabase PostgreSQL

Spring Boot
   |
   | internal REST
   v
Python AI Backend
```

The AI backend separately owns Redis/Celery, RAG/vector infrastructure
and Neo4j where needed.
