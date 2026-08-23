package com.prism.productintelligence.ai.dto;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.UUID;

public class AiJobRequest {

    @JsonProperty("product_context")
    private ProductContext productContext;

    @JsonProperty("project_id")
    private UUID projectId;

    @JsonProperty("product_id")
    private UUID productId;

    @JsonProperty("persist")
    private boolean persist = true;

    @JsonProperty("include_product_intelligence_feedback")
    private boolean includeProductIntelligenceFeedback = true;

    public static class ProductContext {
        @JsonProperty("product_name")
        private String productName;

        @JsonProperty("brand")
        private String brand;

        @JsonProperty("manufacturer")
        private String manufacturer;

        @JsonProperty("model_number")
        private String modelNumber;

        @JsonProperty("category")
        private String category;

        @JsonProperty("description")
        private String description;

        @JsonProperty("sku")
        private String sku;

        @JsonProperty("product_name")
        public String getProductName() {
            return productName;
        }

        public void setProductName(String productName) {
            this.productName = productName;
        }

        @JsonProperty("brand")
        public String getBrand() {
            return brand;
        }

        public void setBrand(String brand) {
            this.brand = brand;
        }

        @JsonProperty("manufacturer")
        public String getManufacturer() {
            return manufacturer;
        }

        public void setManufacturer(String manufacturer) {
            this.manufacturer = manufacturer;
        }

        @JsonProperty("model_number")
        public String getModelNumber() {
            return modelNumber;
        }

        public void setModelNumber(String modelNumber) {
            this.modelNumber = modelNumber;
        }

        @JsonProperty("category")
        public String getCategory() {
            return category;
        }

        public void setCategory(String category) {
            this.category = category;
        }

        @JsonProperty("description")
        public String getDescription() {
            return description;
        }

        public void setDescription(String description) {
            this.description = description;
        }

        @JsonProperty("sku")
        public String getSku() {
            return sku;
        }

        public void setSku(String sku) {
            this.sku = sku;
        }
    }

    @JsonProperty("product_context")
    public ProductContext getProductContext() {
        return productContext;
    }

    public void setProductContext(ProductContext productContext) {
        this.productContext = productContext;
    }

    @JsonProperty("project_id")
    public UUID getProjectId() {
        return projectId;
    }

    public void setProjectId(UUID projectId) {
        this.projectId = projectId;
    }

    @JsonProperty("product_id")
    public UUID getProductId() {
        return productId;
    }

    public void setProductId(UUID productId) {
        this.productId = productId;
    }

    @JsonProperty("persist")
    public boolean isPersist() {
        return persist;
    }

    public void setPersist(boolean persist) {
        this.persist = persist;
    }

    @JsonProperty("include_product_intelligence_feedback")
    public boolean isIncludeProductIntelligenceFeedback() {
        return includeProductIntelligenceFeedback;
    }

    public void setIncludeProductIntelligenceFeedback(boolean includeProductIntelligenceFeedback) {
        this.includeProductIntelligenceFeedback = includeProductIntelligenceFeedback;
    }
}