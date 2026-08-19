# PRISM Spring Boot Folder Structure

## Target project structure

``` text
backend/
├── pom.xml
├── README.md
├── .gitignore
├── .env.example
├── src/
│   ├── main/
│   │   ├── java/com/prism/productintelligence/
│   │   │   ├── PrismApplication.java
│   │   ├── config/
│   │   │   ├── SecurityConfig.java
│   │   │   ├── CorsConfig.java
│   │   │   ├── JacksonConfig.java
│   │   │   ├── AsyncConfig.java
│   │   │   ├── WebClientConfig.java
│   │   │   ├── S3Config.java
│   │   │   └── OpenApiConfig.java
│   │   ├── security/
│   │   │   ├── AuthenticatedUser.java
│   │   │   ├── AuthenticationFilter.java
│   │   │   ├── SecurityContextService.java
│   │   │   ├── OrganizationAccessService.java
│   │   │   └── Role.java
│   │   ├── organization/
│   │   │   ├── controller/OrganizationController.java
│   │   │   ├── dto/CreateOrganizationRequest.java
│   │   │   ├── dto/UpdateOrganizationRequest.java
│   │   │   ├── dto/OrganizationResponse.java
│   │   │   ├── entity/User.java
│   │   │   ├── entity/Organization.java
│   │   │   ├── entity/OrganizationMember.java
│   │   │   ├── repository/UserRepository.java
│   │   │   ├── repository/OrganizationRepository.java
│   │   │   ├── repository/OrganizationMemberRepository.java
│   │   │   └── service/OrganizationService.java
│   │   ├── project/
│   │   │   ├── controller/ProjectController.java
│   │   │   ├── dto/CreateProjectRequest.java
│   │   │   ├── dto/UpdateProjectRequest.java
│   │   │   ├── dto/ProjectResponse.java
│   │   │   ├── entity/Project.java
│   │   │   ├── repository/ProjectRepository.java
│   │   │   └── service/ProjectService.java
│   │   ├── product/
│   │   │   ├── controller/ProductController.java
│   │   │   ├── dto/CreateProductRequest.java
│   │   │   ├── dto/UpdateProductRequest.java
│   │   │   ├── dto/ProductResponse.java
│   │   │   ├── dto/ProductSummaryResponse.java
│   │   │   ├── entity/Product.java
│   │   │   ├── repository/ProductRepository.java
│   │   │   └── service/ProductService.java
│   │   ├── ingestion/
│   │   │   ├── controller/IngestionController.java
│   │   │   ├── dto/ImportResponse.java
│   │   │   ├── dto/ImportSummaryResponse.java
│   │   │   └── service/
│   │   │       ├── CsvIngestionService.java
│   │   │       └── ProductImportService.java
│   │   ├── job/
│   │   │   ├── controller/JobController.java
│   │   │   ├── dto/CreateJobRequest.java
│   │   │   ├── dto/JobResponse.java
│   │   │   ├── dto/JobStatusResponse.java
│   │   │   ├── dto/JobEventResponse.java
│   │   │   ├── entity/Job.java
│   │   │   ├── entity/JobEvent.java
│   │   │   ├── repository/JobRepository.java
│   │   │   ├── repository/JobEventRepository.java
│   │   │   └── service/
│   │   │       ├── JobService.java
│   │   │       ├── JobOrchestrationService.java
│   │   │       └── JobEventService.java
│   │   ├── pipeline/
│   │   │   ├── AiPipelineClient.java
│   │   │   ├── AiPipelineClientImpl.java
│   │   │   ├── AiPipelineRequest.java
│   │   │   ├── AiPipelineResponse.java
│   │   │   ├── AiPipelineEvent.java
│   │   │   └── PipelineStage.java
│   │   ├── sse/
│   │   │   ├── JobSseController.java
│   │   │   ├── JobEventPublisher.java
│   │   │   └── SseConnectionManager.java
│   │   ├── source/
│   │   │   ├── controller/SourceController.java
│   │   │   ├── dto/SourceResponse.java
│   │   │   ├── entity/Source.java
│   │   │   ├── repository/SourceRepository.java
│   │   │   └── service/SourceService.java
│   │   ├── document/
│   │   │   ├── controller/DocumentController.java
│   │   │   ├── dto/DocumentResponse.java
│   │   │   ├── entity/Document.java
│   │   │   ├── repository/DocumentRepository.java
│   │   │   └── service/
│   │   │       ├── DocumentService.java
│   │   │       └── DocumentStorageService.java
│   │   ├── attribute/
│   │   │   ├── controller/AttributeController.java
│   │   │   ├── dto/AttributeResponse.java
│   │   │   ├── dto/AttributeUpdateRequest.java
│   │   │   ├── entity/ProductAttribute.java
│   │   │   ├── repository/ProductAttributeRepository.java
│   │   │   └── service/AttributeService.java
│   │   ├── evidence/
│   │   │   ├── controller/EvidenceController.java
│   │   │   ├── dto/EvidenceResponse.java
│   │   │   ├── entity/AttributeEvidence.java
│   │   │   ├── repository/AttributeEvidenceRepository.java
│   │   │   └── service/EvidenceService.java
│   │   ├── conflict/
│   │   │   ├── controller/ConflictController.java
│   │   │   ├── dto/ConflictResponse.java
│   │   │   ├── dto/ConflictCandidateResponse.java
│   │   │   ├── dto/ResolveConflictRequest.java
│   │   │   ├── entity/Conflict.java
│   │   │   ├── entity/ConflictCandidate.java
│   │   │   ├── repository/ConflictRepository.java
│   │   │   ├── repository/ConflictCandidateRepository.java
│   │   │   └── service/
│   │   │       ├── ConflictService.java
│   │   │       └── ConflictResolutionService.java
│   │   ├── report/
│   │   │   ├── controller/ReportController.java
│   │   │   ├── dto/ReportResponse.java
│   │   │   ├── dto/GenerateReportRequest.java
│   │   │   ├── entity/Report.java
│   │   │   ├── repository/ReportRepository.java
│   │   │   └── service/
│   │   │       ├── ReportService.java
│   │   │       └── ReportStorageService.java
│   │   ├── export/
│   │   │   ├── controller/ExportController.java
│   │   │   ├── mapper/DeliveryFormatMapper.java
│   │   │   └── service/
│   │   │       ├── CsvExportService.java
│   │   │       ├── JsonExportService.java
│   │   │       └── ExportMappingService.java
│   │   ├── storage/
│   │   │   ├── S3StorageService.java
│   │   │   ├── PresignedUrlService.java
│   │   │   └── S3ObjectMetadata.java
│   │   ├── common/
│   │   │   ├── exception/
│   │   │   │   ├── GlobalExceptionHandler.java
│   │   │   │   ├── ResourceNotFoundException.java
│   │   │   │   ├── UnauthorizedException.java
│   │   │   │   ├── ForbiddenException.java
│   │   │   │   ├── InvalidJobStateException.java
│   │   │   │   └── AiBackendException.java
│   │   │   ├── dto/ApiResponse.java
│   │   │   ├── dto/PageResponse.java
│   │   │   ├── dto/ErrorResponse.java
│   │   │   ├── entity/BaseEntity.java
│   │   │   └── util/
│   │   │       ├── SlugGenerator.java
│   │   │       └── HashUtil.java
│   │   └── enums/
│   │       ├── UserStatus.java
│   │       ├── OrganizationRole.java
│   │       ├── ProjectStatus.java
│   │       ├── ProductStatus.java
│   │       ├── JobType.java
│   │       ├── JobStatus.java
│   │       ├── PipelineStage.java
│   │       ├── SourceType.java
│   │       ├── DocumentType.java
│   │       ├── DocumentStatus.java
│   │       ├── AttributeStatus.java
│   │       ├── ValidationStatus.java
│   │       ├── ExtractionMethod.java
│   │       ├── ConflictStatus.java
│   │       ├── ConflictType.java
│   │       ├── ResolutionMethod.java
│   │       ├── ReportType.java
│   │       ├── ReportStatus.java
│   │       └── ReportFormat.java
│   └── resources/
│       ├── application.yml
│       ├── application-dev.yml
│       ├── application-prod.yml
│       └── db/migration/
│           ├── V1__create_extensions.sql
│           ├── V2__create_enum_types.sql
│           ├── V3__create_users.sql
│           ├── V4__create_organizations.sql
│           ├── V5__create_organization_members.sql
│           ├── V6__create_projects.sql
│           ├── V7__create_products.sql
│           ├── V8__create_jobs.sql
│           ├── V9__create_job_events.sql
│           ├── V10__create_sources.sql
│           ├── V11__create_documents.sql
│           ├── V12__create_product_attributes.sql
│           ├── V13__create_attribute_evidence.sql
│           ├── V14__create_conflicts.sql
│           ├── V15__create_conflict_candidates.sql
│           ├── V16__create_reports.sql
│           ├── V17__create_indexes.sql
│           └── V18__add_product_current_job_fk.sql
└── docs/
    ├── PRISM_SPRING_BOOT_BACKEND_MASTER_PLAN.md
    ├── SPRING_BOOT_FOLDER_STRUCTURE.md
    ├── SUPABASE_DATABASE_SETUP.md
    └── AI_BACKEND_INTEGRATION_CONTRACT.md
```

## Naming decisions

Root package: `com.prism.productintelligence`

Feature packages are singular: - organization - project - product -
job - source - document - attribute - evidence - conflict - report

`ingestion` is used for CSV/catalogue ingestion.

`pipeline` contains the AI client contract.

`sse` contains Server-Sent Events.

`storage` contains S3 integration.

## Responsibilities

Controllers handle HTTP only.

Services contain business logic and transaction boundaries.

Repositories contain persistence logic.

Entities map to database tables.

DTOs define external API contracts.

Mappers convert entities/domain models into API/export formats.

Clients communicate with external services.

## Important

Do not create 12 Spring services for the 12 AI pipeline stages. Those
stages belong to Python/LangGraph.

Do not add LLM logic, web research (SearXNG/Crawl4AI) logic, OCR, RAG or vector search to the
Spring controllers/services.

Create the folders first, then implement features incrementally.
