package com.prism.productintelligence.security;

import com.prism.productintelligence.enums.OrganizationRole;

import java.util.UUID;

public class AuthenticatedUser {
    private final UUID userId;
    private final String email;
    private final UUID organizationId;
    private final OrganizationRole role;

    public AuthenticatedUser(UUID userId, String email, UUID organizationId, OrganizationRole role) {
        this.userId = userId;
        this.email = email;
        this.organizationId = organizationId;
        this.role = role;
    }

    public UUID getUserId() {
        return userId;
    }

    public String getEmail() {
        return email;
    }

    public UUID getOrganizationId() {
        return organizationId;
    }

    public OrganizationRole getRole() {
        return role;
    }
}
