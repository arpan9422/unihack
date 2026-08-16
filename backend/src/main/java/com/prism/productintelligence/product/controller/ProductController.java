package com.prism.productintelligence.product.controller;

import com.prism.productintelligence.common.dto.ApiResponse;
import com.prism.productintelligence.common.dto.PageResponse;
import com.prism.productintelligence.product.dto.CreateProductRequest;
import com.prism.productintelligence.product.dto.ProductResponse;
import com.prism.productintelligence.product.dto.ProductSummaryResponse;
import com.prism.productintelligence.product.dto.UpdateProductRequest;
import com.prism.productintelligence.product.service.ProductService;
import jakarta.validation.Valid;
import org.springframework.data.domain.Pageable;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.Map;
import java.util.UUID;

@RestController
@RequestMapping
public class ProductController {

    private final ProductService productService;
    private final com.prism.productintelligence.product.service.ProductIntelligenceService intelligenceService;

    public ProductController(ProductService productService, com.prism.productintelligence.product.service.ProductIntelligenceService intelligenceService) {
        this.productService = productService;
        this.intelligenceService = intelligenceService;
    }

    @PostMapping("/api/projects/{projectId}/products")
    public ResponseEntity<ApiResponse<ProductResponse>> createProduct(@PathVariable UUID projectId, @Valid @RequestBody CreateProductRequest request) {
        ProductResponse response = productService.createProduct(projectId, request);
        return new ResponseEntity<>(ApiResponse.success("Product created successfully", response), HttpStatus.CREATED);
    }

    @GetMapping("/api/projects/{projectId}/products")
    public ResponseEntity<ApiResponse<PageResponse<ProductSummaryResponse>>> getProjectProducts(@PathVariable UUID projectId, Pageable pageable) {
        PageResponse<ProductSummaryResponse> response = productService.getProjectProducts(projectId, pageable);
        return ResponseEntity.ok(ApiResponse.success(response));
    }

    @GetMapping("/api/products/{productId}")
    public ResponseEntity<ApiResponse<ProductResponse>> getProduct(@PathVariable UUID productId) {
        ProductResponse response = productService.getProduct(productId);
        return ResponseEntity.ok(ApiResponse.success(response));
    }

    @PatchMapping("/api/products/{productId}")
    public ResponseEntity<ApiResponse<ProductResponse>> updateProduct(@PathVariable UUID productId, @RequestBody UpdateProductRequest request) {
        ProductResponse response = productService.updateProduct(productId, request);
        return ResponseEntity.ok(ApiResponse.success("Product updated successfully", response));
    }

    @DeleteMapping("/api/products/{productId}")
    public ResponseEntity<ApiResponse<Void>> deleteProduct(@PathVariable UUID productId) {
        productService.deleteProduct(productId);
        return ResponseEntity.ok(ApiResponse.success("Product deleted successfully", null));
    }

    @GetMapping("/api/products/{productId}/intelligence")
    public ResponseEntity<ApiResponse<com.prism.productintelligence.product.dto.ProductIntelligenceResponse>> getProductIntelligence(@PathVariable UUID productId) {
        com.prism.productintelligence.product.dto.ProductIntelligenceResponse intelligence = intelligenceService.getProductIntelligence(productId);
        return ResponseEntity.ok(ApiResponse.success(intelligence));
    }
}
