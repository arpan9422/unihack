package com.prism.productintelligence.organization.controller;

import com.prism.productintelligence.common.dto.ApiResponse;
import com.prism.productintelligence.common.exception.UnauthorizedException;
import com.prism.productintelligence.organization.dto.CreateOrganizationRequest;
import com.prism.productintelligence.organization.dto.OrganizationResponse;
import com.prism.productintelligence.organization.dto.UpdateOrganizationRequest;
import com.prism.productintelligence.organization.service.OrganizationService;
import com.prism.productintelligence.security.AuthenticatedUser;
import com.prism.productintelligence.security.SecurityContextService;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/organizations")
public class OrganizationController {

    private final OrganizationService organizationService;
    private final SecurityContextService securityContextService;

    public OrganizationController(OrganizationService organizationService,
                                  SecurityContextService securityContextService) {
        this.organizationService = organizationService;
        this.securityContextService = securityContextService;
    }

    @PostMapping
    public ResponseEntity<ApiResponse<OrganizationResponse>> createOrganization(
            @Valid @RequestBody CreateOrganizationRequest request) {

        AuthenticatedUser caller = securityContextService.requireCurrentUser();
        OrganizationResponse response = organizationService.createOrganization(request, caller.getUserId());
        return new ResponseEntity<>(ApiResponse.success("Organisation created successfully", response),
                HttpStatus.CREATED);
    }

    @GetMapping("/{id}")
    public ResponseEntity<ApiResponse<OrganizationResponse>> getOrganization(@PathVariable UUID id) {
        OrganizationResponse response = organizationService.getOrganization(id);
        return ResponseEntity.ok(ApiResponse.success(response));
    }

    /**
     * Returns all organisations that the authenticated caller belongs to.
     * The userId query param is kept for backward compat but the caller's own id is used for security.
     */
    @GetMapping("/my")
    public ResponseEntity<ApiResponse<List<OrganizationResponse>>> getMyOrganizations() {
        AuthenticatedUser caller = securityContextService.requireCurrentUser();
        List<OrganizationResponse> response = organizationService.getUserOrganizations(caller.getUserId());
        return ResponseEntity.ok(ApiResponse.success(response));
    }

    @PatchMapping("/{id}")
    public ResponseEntity<ApiResponse<OrganizationResponse>> updateOrganization(
            @PathVariable UUID id,
            @RequestBody UpdateOrganizationRequest request) {

        OrganizationResponse response = organizationService.updateOrganization(id, request);
        return ResponseEntity.ok(ApiResponse.success("Organisation updated successfully", response));
    }
}
