package com.prism.productintelligence.security;

import org.springframework.stereotype.Service;

import java.util.Optional;

@Service
public class SecurityContextService {

    public Optional<AuthenticatedUser> getCurrentUser() {
        // TODO: Retrieve current authenticated user from SecurityContext
        return Optional.empty();
    }
}
