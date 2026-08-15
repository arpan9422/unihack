package com.prism.productintelligence.project.service;

import com.prism.productintelligence.common.exception.ResourceNotFoundException;
import com.prism.productintelligence.common.util.SlugGenerator;
import com.prism.productintelligence.project.dto.CreateProjectRequest;
import com.prism.productintelligence.project.dto.ProjectResponse;
import com.prism.productintelligence.project.dto.UpdateProjectRequest;
import com.prism.productintelligence.project.entity.Project;
import com.prism.productintelligence.project.repository.ProjectRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.UUID;

@Service
public class ProjectService {

    private final ProjectRepository projectRepository;

    public ProjectService(ProjectRepository projectRepository) {
        this.projectRepository = projectRepository;
    }

    @Transactional
    public ProjectResponse createProject(UUID organizationId, CreateProjectRequest request) {
        String slug = generateUniqueSlug(organizationId, request.getName());

        Project project = new Project();
        project.setOrganizationId(organizationId);
        project.setName(request.getName());
        project.setSlug(slug);
        project.setDescription(request.getDescription());

        project = projectRepository.save(project);
        return toResponse(project);
    }

    @Transactional(readOnly = true)
    public List<ProjectResponse> getOrganizationProjects(UUID organizationId) {
        return projectRepository.findByOrganizationId(organizationId)
                .stream()
                .map(this::toResponse)
                .toList();
    }

    @Transactional(readOnly = true)
    public ProjectResponse getProject(UUID projectId) {
        Project project = projectRepository.findById(projectId)
                .orElseThrow(() -> new ResourceNotFoundException("Project not found: " + projectId));
        return toResponse(project);
    }

    @Transactional
    public ProjectResponse updateProject(UUID projectId, UpdateProjectRequest request) {
        Project project = projectRepository.findById(projectId)
                .orElseThrow(() -> new ResourceNotFoundException("Project not found: " + projectId));

        if (request.getName() != null && !request.getName().isBlank()) {
            project.setName(request.getName());
        }
        if (request.getDescription() != null) {
            project.setDescription(request.getDescription());
        }

        project = projectRepository.save(project);
        return toResponse(project);
    }

    // -------------------------------------------------------------------------
    // Private helpers
    // -------------------------------------------------------------------------

    private String generateUniqueSlug(UUID organizationId, String name) {
        String base = SlugGenerator.toSlug(name);
        String slug = base;
        int attempt = 1;
        while (projectRepository.findByOrganizationIdAndSlug(organizationId, slug).isPresent()) {
            slug = base + "-" + attempt++;
        }
        return slug;
    }

    private ProjectResponse toResponse(Project project) {
        ProjectResponse r = new ProjectResponse();
        r.setId(project.getId());
        r.setOrganizationId(project.getOrganizationId());
        r.setName(project.getName());
        r.setSlug(project.getSlug());
        r.setDescription(project.getDescription());
        r.setStatus(project.getStatus());
        r.setCreatedAt(project.getCreatedAt());
        r.setUpdatedAt(project.getUpdatedAt());
        return r;
    }
}
