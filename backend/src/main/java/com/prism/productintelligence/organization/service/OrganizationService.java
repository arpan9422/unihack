package com.prism.productintelligence.organization.service;

import com.prism.productintelligence.common.exception.ResourceNotFoundException;
import com.prism.productintelligence.common.util.SlugGenerator;
import com.prism.productintelligence.enums.OrganizationRole;
import com.prism.productintelligence.organization.dto.CreateOrganizationRequest;
import com.prism.productintelligence.organization.dto.OrganizationResponse;
import com.prism.productintelligence.organization.dto.UpdateOrganizationRequest;
import com.prism.productintelligence.organization.entity.Organization;
import com.prism.productintelligence.organization.entity.OrganizationMember;
import com.prism.productintelligence.organization.repository.OrganizationMemberRepository;
import com.prism.productintelligence.organization.repository.OrganizationRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.UUID;

@Service
public class OrganizationService {

    private final OrganizationRepository organizationRepository;
    private final OrganizationMemberRepository organizationMemberRepository;

    public OrganizationService(OrganizationRepository organizationRepository,
                               OrganizationMemberRepository organizationMemberRepository) {
        this.organizationRepository = organizationRepository;
        this.organizationMemberRepository = organizationMemberRepository;
    }

    @Transactional
    public OrganizationResponse createOrganization(CreateOrganizationRequest request, UUID creatorUserId) {
        String slug = generateUniqueSlug(request.getName());

        Organization org = new Organization();
        org.setName(request.getName());
        org.setSlug(slug);
        org.setDescription(request.getDescription());

        org = organizationRepository.save(org);

        // Add the creator as OWNER
        OrganizationMember member = new OrganizationMember();
        member.setOrganizationId(org.getId());
        member.setUserId(creatorUserId);
        member.setRole(OrganizationRole.OWNER);
        organizationMemberRepository.save(member);

        return toResponse(org);
    }

    @Transactional(readOnly = true)
    public OrganizationResponse getOrganization(UUID id) {
        Organization org = organizationRepository.findById(id)
                .orElseThrow(() -> new ResourceNotFoundException("Organisation not found: " + id));
        return toResponse(org);
    }

    @Transactional(readOnly = true)
    public List<OrganizationResponse> getUserOrganizations(UUID userId) {
        return organizationMemberRepository.findByUserId(userId).stream()
                .map(member -> organizationRepository.findById(member.getOrganizationId()))
                .filter(java.util.Optional::isPresent)
                .map(java.util.Optional::get)
                .map(this::toResponse)
                .toList();
    }

    @Transactional
    public OrganizationResponse updateOrganization(UUID id, UpdateOrganizationRequest request) {
        Organization org = organizationRepository.findById(id)
                .orElseThrow(() -> new ResourceNotFoundException("Organisation not found: " + id));

        if (request.getName() != null && !request.getName().isBlank()) {
            org.setName(request.getName());
        }
        if (request.getDescription() != null) {
            org.setDescription(request.getDescription());
        }

        org = organizationRepository.save(org);
        return toResponse(org);
    }

    // -------------------------------------------------------------------------
    // Private helpers
    // -------------------------------------------------------------------------

    private String generateUniqueSlug(String name) {
        String base = SlugGenerator.toSlug(name);
        String slug = base;
        int attempt = 1;
        while (organizationRepository.findBySlug(slug).isPresent()) {
            slug = base + "-" + attempt++;
        }
        return slug;
    }

    private OrganizationResponse toResponse(Organization org) {
        OrganizationResponse r = new OrganizationResponse();
        r.setId(org.getId());
        r.setName(org.getName());
        r.setSlug(org.getSlug());
        r.setDescription(org.getDescription());
        r.setCreatedAt(org.getCreatedAt());
        r.setUpdatedAt(org.getUpdatedAt());
        return r;
    }
}
