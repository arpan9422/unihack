package com.prism.productintelligence.project.controller;

import com.prism.productintelligence.common.dto.ApiResponse;
import com.prism.productintelligence.project.dto.CreateProjectRequest;
import com.prism.productintelligence.project.dto.ProjectResponse;
import com.prism.productintelligence.project.dto.UpdateProjectRequest;
import com.prism.productintelligence.project.service.ProjectService;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping
public class ProjectController {

    private final ProjectService projectService;

    public ProjectController(ProjectService projectService) {
        this.projectService = projectService;
    }

    @GetMapping("/api/organizations/{orgId}/projects")
    @PreAuthorize("@tenantSecurity.canAccessOrganization(#orgId)")
    public ResponseEntity<ApiResponse<List<ProjectResponse>>> getOrganizationProjects(@PathVariable UUID orgId) {
        List<ProjectResponse> response = projectService.getOrganizationProjects(orgId);
        return ResponseEntity.ok(ApiResponse.success(response));
    }

    @PostMapping("/api/organizations/{orgId}/projects")
    @PreAuthorize("@tenantSecurity.canAccessOrganization(#orgId)")
    public ResponseEntity<ApiResponse<ProjectResponse>> createProject(@PathVariable UUID orgId, @Valid @RequestBody CreateProjectRequest request) {
        ProjectResponse response = projectService.createProject(orgId, request);
        return new ResponseEntity<>(ApiResponse.success("Project created successfully", response), HttpStatus.CREATED);
    }

    @GetMapping("/api/projects/{projectId}")
    @PreAuthorize("@tenantSecurity.canAccessProject(#projectId)")
    public ResponseEntity<ApiResponse<ProjectResponse>> getProject(@PathVariable UUID projectId) {
        ProjectResponse response = projectService.getProject(projectId);
        return ResponseEntity.ok(ApiResponse.success(response));
    }

    @PatchMapping("/api/projects/{projectId}")
    @PreAuthorize("@tenantSecurity.canAccessProject(#projectId)")
    public ResponseEntity<ApiResponse<ProjectResponse>> updateProject(@PathVariable UUID projectId, @RequestBody UpdateProjectRequest request) {
        ProjectResponse response = projectService.updateProject(projectId, request);
        return ResponseEntity.ok(ApiResponse.success("Project updated successfully", response));
    }
}
