package com.prism.productintelligence.ai.dto;

import com.prism.productintelligence.enums.JobType;
import java.util.UUID;

public class AiJobRequest {
    private UUID jobId;
    private UUID productId;
    private UUID projectId;
    private JobType jobType;
    private ProductInput input;

    public static class ProductInput {
        private String productName;
        private String brand;
        private String manufacturer;
        private String modelNumber;
        private String category;
        private String description;
        private String skuOrId;

        // Getters and Setters

        public String getProductName() {
            return productName;
        }

        public void setProductName(String productName) {
            this.productName = productName;
        }

        public String getBrand() {
            return brand;
        }

        public void setBrand(String brand) {
            this.brand = brand;
        }

        public String getManufacturer() {
            return manufacturer;
        }

        public void setManufacturer(String manufacturer) {
            this.manufacturer = manufacturer;
        }

        public String getModelNumber() {
            return modelNumber;
        }

        public void setModelNumber(String modelNumber) {
            this.modelNumber = modelNumber;
        }

        public String getCategory() {
            return category;
        }

        public void setCategory(String category) {
            this.category = category;
        }

        public String getDescription() {
            return description;
        }

        public void setDescription(String description) {
            this.description = description;
        }

        public String getSkuOrId() {
            return skuOrId;
        }

        public void setSkuOrId(String skuOrId) {
            this.skuOrId = skuOrId;
        }
    }

    // Getters and Setters

    public UUID getJobId() {
        return jobId;
    }

    public void setJobId(UUID jobId) {
        this.jobId = jobId;
    }

    public UUID getProductId() {
        return productId;
    }

    public void setProductId(UUID productId) {
        this.productId = productId;
    }

    public UUID getProjectId() {
        return projectId;
    }

    public void setProjectId(UUID projectId) {
        this.projectId = projectId;
    }

    public JobType getJobType() {
        return jobType;
    }

    public void setJobType(JobType jobType) {
        this.jobType = jobType;
    }

    public ProductInput getInput() {
        return input;
    }

    public void setInput(ProductInput input) {
        this.input = input;
    }
}
