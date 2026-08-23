package com.prism.productintelligence.security;

import com.prism.productintelligence.attribute.entity.ProductAttribute;
import com.prism.productintelligence.attribute.repository.ProductAttributeRepository;
import com.prism.productintelligence.conflict.entity.Conflict;
import com.prism.productintelligence.conflict.repository.ConflictRepository;
import com.prism.productintelligence.job.entity.Job;
import com.prism.productintelligence.job.repository.JobRepository;
import com.prism.productintelligence.product.entity.Product;
import com.prism.productintelligence.product.repository.ProductRepository;
import com.prism.productintelligence.project.entity.Project;
import com.prism.productintelligence.project.repository.ProjectRepository;
import com.prism.productintelligence.report.entity.Report;
import com.prism.productintelligence.report.repository.ReportRepository;
import org.springframework.stereotype.Component;

import java.util.Optional;
import java.util.UUID;

/**
 * Spring Security expression root component for tenant-boundary enforcement.
 *
 * Used in {@code @PreAuthorize("@tenantSecurity.can…(#id)")} annotations on
 * controller methods. Each method resolves the organisation that owns the
 * given resource and delegates to {@link OrganizationAccessService} to check
 * whether the currently authenticated user is a member of that organisation.
 *
 * Returning {@code false} causes Spring to throw {@code AccessDeniedException}
 * which the global error handler maps to a 403 response.
 */
@Component("tenantSecurity")
public class TenantSecurityService {

    private final SecurityContextService securityContextService;
    private final OrganizationAccessService organizationAccessService;
    private final ProductRepository productRepository;
    private final ProjectRepository projectRepository;
    private final JobRepository jobRepository;
    private final ConflictRepository conflictRepository;
    private final ProductAttributeRepository attributeRepository;
    private final ReportRepository reportRepository;

    public TenantSecurityService(
            SecurityContextService securityContextService,
            OrganizationAccessService organizationAccessService,
            ProductRepository productRepository,
            ProjectRepository projectRepository,
            JobRepository jobRepository,
            ConflictRepository conflictRepository,
            ProductAttributeRepository attributeRepository,
            ReportRepository reportRepository) {
        this.securityContextService = securityContextService;
        this.organizationAccessService = organizationAccessService;
        this.productRepository = productRepository;
        this.projectRepository = projectRepository;
        this.jobRepository = jobRepository;
        this.conflictRepository = conflictRepository;
        this.attributeRepository = attributeRepository;
        this.reportRepository = reportRepository;
    }

    // -------------------------------------------------------------------------
    // Organisation-level check
    // -------------------------------------------------------------------------

    /**
     * User must be a member of the given organisation.
     */
    public boolean canAccessOrganization(UUID organizationId) {
        return currentUserId()
                .map(uid -> organizationAccessService.hasAccess(uid, organizationId))
                .orElse(false);
    }

    // -------------------------------------------------------------------------
    // Project-level check (looks up the project → derives organisationId)
    // -------------------------------------------------------------------------

    public boolean canAccessProject(UUID projectId) {
        return projectRepository.findById(projectId)
                .map(Project::getOrganizationId)
                .map(orgId -> currentUserId()
                        .map(uid -> organizationAccessService.hasAccess(uid, orgId))
                        .orElse(false))
                .orElse(false);
    }

    // -------------------------------------------------------------------------
    // Product-level check  (product → project → organisation)
    // -------------------------------------------------------------------------

    public boolean canAccessProduct(UUID productId) {
        return productRepository.findById(productId)
                .map(Product::getProjectId)
                .flatMap(projectRepository::findById)
                .map(Project::getOrganizationId)
                .map(orgId -> currentUserId()
                        .map(uid -> organizationAccessService.hasAccess(uid, orgId))
                        .orElse(false))
                .orElse(false);
    }

    // -------------------------------------------------------------------------
    // Attribute-level check  (attribute → product → ...)
    // -------------------------------------------------------------------------

    public boolean canAccessAttribute(UUID attributeId) {
        return attributeRepository.findById(attributeId)
                .map(ProductAttribute::getProductId)
                .map(this::canAccessProduct)
                .orElse(false);
    }

    // -------------------------------------------------------------------------
    // Job-level check  (job → product → project → organisation)
    // -------------------------------------------------------------------------

    public boolean canAccessJob(UUID jobId) {
        return jobRepository.findById(jobId)
                .map(Job::getProductId)
                .map(this::canAccessProduct)
                .orElse(false);
    }

    // -------------------------------------------------------------------------
    // Conflict-level check  (conflict → product → ...)
    // -------------------------------------------------------------------------

    public boolean canAccessConflict(UUID conflictId) {
        return conflictRepository.findById(conflictId)
                .map(Conflict::getProductId)
                .map(this::canAccessProduct)
                .orElse(false);
    }

    // -------------------------------------------------------------------------
    // Report-level check  (report → product → ...)
    // -------------------------------------------------------------------------

    public boolean canAccessReport(UUID reportId) {
        return reportRepository.findById(reportId)
                .map(Report::getProductId)
                .map(this::canAccessProduct)
                .orElse(false);
    }

    // -------------------------------------------------------------------------
    // Helper
    // -------------------------------------------------------------------------

    private Optional<UUID> currentUserId() {
        return securityContextService.getCurrentUser().map(AuthenticatedUser::getUserId);
    }
}
