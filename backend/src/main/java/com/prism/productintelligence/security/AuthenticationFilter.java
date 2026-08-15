package com.prism.productintelligence.security;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.util.Collections;
import java.util.UUID;

/**
 * MVP Authentication Filter.
 *
 * For the MVP phase, this filter accepts a simple header-based identity:
 *   X-User-Id    - UUID of the user (required)
 *   X-User-Email - Email of the user (optional, defaults to placeholder)
 *
 * When these headers are present, the user is authenticated and placed
 * in the Spring Security context so downstream services can retrieve them
 * via SecurityContextService.
 *
 * A proper JWT / Supabase-token verifier should replace this in production.
 */
@Component
public class AuthenticationFilter extends OncePerRequestFilter {

    @Override
    protected void doFilterInternal(HttpServletRequest request,
                                    HttpServletResponse response,
                                    FilterChain filterChain)
            throws ServletException, IOException {

        String userIdHeader = request.getHeader("X-User-Id");
        String userEmail    = request.getHeader("X-User-Email");

        if (userIdHeader != null && !userIdHeader.isBlank()) {
            try {
                UUID userId = UUID.fromString(userIdHeader.trim());
                String email = (userEmail != null && !userEmail.isBlank())
                        ? userEmail.trim()
                        : "dev@prism.local";

                // Build a lightweight principal — no organisation context here yet;
                // OrganizationAccessService enforces tenant checks per-request.
                AuthenticatedUser principal = new AuthenticatedUser(
                        userId,
                        email,
                        null,   // organisationId is resolved per-request from path variables
                        null    // role is resolved per-request from OrganizationMember table
                );

                UsernamePasswordAuthenticationToken auth =
                        new UsernamePasswordAuthenticationToken(
                                principal, null, Collections.emptyList());

                SecurityContextHolder.getContext().setAuthentication(auth);
            } catch (IllegalArgumentException ignored) {
                // Malformed UUID — treat as unauthenticated; downstream 401 will fire if needed
            }
        }

        filterChain.doFilter(request, response);
    }
}
