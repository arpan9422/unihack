package com.prism.productintelligence.project.dto;

import com.prism.productintelligence.enums.ProjectStatus;

public class UpdateProjectRequest {

    private String name;
    private String description;
    private ProjectStatus status;

    public String getName() {
        return name;
    }

    public void setName(String name) {
        this.name = name;
    }

    public String getDescription() {
        return description;
    }

    public void setDescription(String description) {
        this.description = description;
    }

    public ProjectStatus getStatus() {
        return status;
    }

    public void setStatus(ProjectStatus status) {
        this.status = status;
    }
}
