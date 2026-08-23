package com.prism.productintelligence.security;

import com.prism.productintelligence.common.exception.ForbiddenException;
import com.prism.productintelligence.enums.OrganizationRole;
import com.prism.productintelligence.organization.entity.OrganizationMember;
import com.prism.productintelligence.organization.repository.OrganizationMemberRepository;
import org.springframework.stereotype.Service;

import java.util.Optional;
import java.util.UUID;

/**
 * Enforces the tenant boundary: every user action on organisation-scoped
 * resources (projects, products, jobs, …) must pass through this service.
 *
 * The primary boundary is: does the requesting user have a membership record
 * for the target organisation, and does their role satisfy the required minimum?
 */
@Service
public class OrganizationAccessService {

    private final OrganizationMemberRepository memberRepository;

    public OrganizationAccessService(OrganizationMemberRepository memberRepository) {
        this.memberRepository = memberRepository;
    }

    /**
     * Returns true when the user is a member of the given organisation (any role).
     */
    public boolean hasAccess(UUID userId, UUID organizationId) {
        return memberRepository.findByOrganizationIdAndUserId(organizationId, userId).isPresent();
    }

    /**
     * Throws ForbiddenException if the user has no membership in the organisation.
     */
    public void assertAccess(UUID userId, UUID organizationId) {
        if (!hasAccess(userId, organizationId)) {
            throw new ForbiddenException(
                    "You do not have access to organisation " + organizationId);
        }
    }

    /**
     * Returns the resolved role for the user in the organisation,
     * or empty if they are not a member.
     */
    public Optional<OrganizationRole> getRole(UUID userId, UUID organizationId) {
        return memberRepository.findByOrganizationIdAndUserId(organizationId, userId)
                .map(OrganizationMember::getRole);
    }

    /**
     * Asserts that the user holds one of the required roles.
     */
    public void assertRole(UUID userId, UUID organizationId, OrganizationRole... allowedRoles) {
        OrganizationRole actual = getRole(userId, organizationId)
                .orElseThrow(() -> new ForbiddenException(
                        "You do not have access to organisation " + organizationId));

        for (OrganizationRole allowed : allowedRoles) {
            if (actual == allowed) return;
        }
        throw new ForbiddenException("Insufficient role for this operation");
    }
}
