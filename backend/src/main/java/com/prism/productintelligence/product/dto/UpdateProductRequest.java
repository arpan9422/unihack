package com.prism.productintelligence.product.dto;

import com.prism.productintelligence.enums.ProductStatus;

public class UpdateProductRequest {

    private String productName;
    private String brand;
    private String manufacturer;
    private String modelNumber;
    private String category;
    private String description;
    private String skuOrId;
    private ProductStatus status;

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

    public ProductStatus getStatus() {
        return status;
    }

    public void setStatus(ProductStatus status) {
        this.status = status;
    }
}
