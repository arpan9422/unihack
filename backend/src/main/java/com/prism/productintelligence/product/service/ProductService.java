package com.prism.productintelligence.product.service;

import com.prism.productintelligence.common.dto.PageResponse;
import com.prism.productintelligence.common.exception.ResourceNotFoundException;
import com.prism.productintelligence.product.dto.CreateProductRequest;
import com.prism.productintelligence.product.dto.ProductResponse;
import com.prism.productintelligence.product.dto.ProductSummaryResponse;
import com.prism.productintelligence.product.dto.UpdateProductRequest;
import com.prism.productintelligence.product.entity.Product;
import com.prism.productintelligence.product.repository.ProductRepository;
import com.prism.productintelligence.project.repository.ProjectRepository;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.Map;
import java.util.UUID;

@Service
public class ProductService {

    private final ProductRepository productRepository;
    private final ProjectRepository projectRepository;

    public ProductService(ProductRepository productRepository,
                          ProjectRepository projectRepository) {
        this.productRepository = productRepository;
        this.projectRepository = projectRepository;
    }

    @Transactional
    public ProductResponse createProduct(UUID projectId, CreateProductRequest request) {
        // Verify the parent project exists
        projectRepository.findById(projectId)
                .orElseThrow(() -> new ResourceNotFoundException("Project not found: " + projectId));

        Product product = new Product();
        product.setProjectId(projectId);
        product.setProductName(request.getProductName());
        product.setBrand(request.getBrand());
        product.setManufacturer(request.getManufacturer());
        product.setModelNumber(request.getModelNumber());
        product.setCategory(request.getCategory());
        product.setDescription(request.getDescription());
        product.setSkuOrId(request.getSkuOrId());

        product = productRepository.save(product);
        return toResponse(product);
    }

    @Transactional(readOnly = true)
    public PageResponse<ProductSummaryResponse> getProjectProducts(UUID projectId, Pageable pageable) {
        Page<Product> page = productRepository.findByProjectId(projectId, pageable);
        return new PageResponse<>(
                page.getContent().stream().map(this::toSummaryResponse).toList(),
                page.getNumber(),
                page.getSize(),
                page.getTotalElements(),
                page.getTotalPages(),
                page.isLast()
        );
    }

    @Transactional(readOnly = true)
    public ProductResponse getProduct(UUID productId) {
        Product product = productRepository.findById(productId)
                .orElseThrow(() -> new ResourceNotFoundException("Product not found: " + productId));
        return toResponse(product);
    }

    @Transactional
    public ProductResponse updateProduct(UUID productId, UpdateProductRequest request) {
        Product product = productRepository.findById(productId)
                .orElseThrow(() -> new ResourceNotFoundException("Product not found: " + productId));

        if (request.getProductName() != null && !request.getProductName().isBlank()) {
            product.setProductName(request.getProductName());
        }
        if (request.getBrand() != null)        product.setBrand(request.getBrand());
        if (request.getManufacturer() != null) product.setManufacturer(request.getManufacturer());
        if (request.getModelNumber() != null)  product.setModelNumber(request.getModelNumber());
        if (request.getCategory() != null)     product.setCategory(request.getCategory());
        if (request.getDescription() != null)  product.setDescription(request.getDescription());
        if (request.getSkuOrId() != null)      product.setSkuOrId(request.getSkuOrId());

        product = productRepository.save(product);
        return toResponse(product);
    }

    @Transactional
    public void deleteProduct(UUID productId) {
        Product product = productRepository.findById(productId)
                .orElseThrow(() -> new ResourceNotFoundException("Product not found: " + productId));
        productRepository.delete(product);
    }

    /**
     * Aggregated product intelligence endpoint.
     * For now returns product identity + live status.
     * Subsequent phases will populate attributes, sources, conflicts, etc.
     */
    @Transactional(readOnly = true)
    public Map<String, Object> getProductIntelligence(UUID productId) {
        Product product = productRepository.findById(productId)
                .orElseThrow(() -> new ResourceNotFoundException("Product not found: " + productId));

        return Map.of(
                "productId",          product.getId(),
                "productName",        product.getProductName(),
                "brand",              product.getBrand()        != null ? product.getBrand()        : "",
                "manufacturer",       product.getManufacturer() != null ? product.getManufacturer() : "",
                "modelNumber",        product.getModelNumber()  != null ? product.getModelNumber()  : "",
                "category",           product.getCategory()     != null ? product.getCategory()     : "",
                "status",             product.getStatus(),
                "overallConfidence",  product.getOverallConfidence() != null ? product.getOverallConfidence() : 0.0,
                "currentJobId",       product.getCurrentJobId() != null ? product.getCurrentJobId().toString() : null,
                "attributes",         java.util.List.of()   // populated in Phase 2
        );
    }

    // -------------------------------------------------------------------------
    // Private helpers
    // -------------------------------------------------------------------------

    private ProductResponse toResponse(Product product) {
        ProductResponse r = new ProductResponse();
        r.setId(product.getId());
        r.setProjectId(product.getProjectId());
        r.setProductName(product.getProductName());
        r.setBrand(product.getBrand());
        r.setManufacturer(product.getManufacturer());
        r.setModelNumber(product.getModelNumber());
        r.setCategory(product.getCategory());
        r.setDescription(product.getDescription());
        r.setSkuOrId(product.getSkuOrId());
        r.setStatus(product.getStatus());
        r.setCurrentJobId(product.getCurrentJobId());
        r.setOverallConfidence(product.getOverallConfidence());
        r.setCreatedAt(product.getCreatedAt());
        r.setUpdatedAt(product.getUpdatedAt());
        return r;
    }

    private ProductSummaryResponse toSummaryResponse(Product product) {
        ProductSummaryResponse r = new ProductSummaryResponse();
        r.setId(product.getId());
        r.setProjectId(product.getProjectId());
        r.setProductName(product.getProductName());
        r.setBrand(product.getBrand());
        r.setManufacturer(product.getManufacturer());
        r.setModelNumber(product.getModelNumber());
        r.setCategory(product.getCategory());
        r.setStatus(product.getStatus());
        r.setOverallConfidence(product.getOverallConfidence());
        r.setCurrentJobId(product.getCurrentJobId());
        r.setCreatedAt(product.getCreatedAt());
        r.setUpdatedAt(product.getUpdatedAt());
        return r;
    }
}
