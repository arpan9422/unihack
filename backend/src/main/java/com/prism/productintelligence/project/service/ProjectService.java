package com.prism.productintelligence.project.service;

import com.prism.productintelligence.project.dto.CreateProjectRequest;
import com.prism.productintelligence.project.dto.ProjectResponse;
import com.prism.productintelligence.project.dto.UpdateProjectRequest;
import com.prism.productintelligence.project.repository.ProjectRepository;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.UUID;

@Service
public class ProjectService {

    private final ProjectRepository projectRepository;

    public ProjectService(ProjectRepository projectRepository) {
        this.projectRepository = projectRepository;
    }

    public ProjectResponse createProject(UUID organizationId, CreateProjectRequest request) {
        // TODO: Implement project creation
        return new ProjectResponse();
    }

    public List<ProjectResponse> getOrganizationProjects(UUID organizationId) {
        // TODO: Implement list organization projects
        return List.of();
    }

    public ProjectResponse getProject(UUID projectId) {
        // TODO: Implement get project by ID
        return new ProjectResponse();
    }

    public ProjectResponse updateProject(UUID projectId, UpdateProjectRequest request) {
        // TODO: Implement update project
        return new ProjectResponse();
    }
}
