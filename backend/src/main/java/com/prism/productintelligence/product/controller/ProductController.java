package com.prism.productintelligence.product.controller;

import com.prism.productintelligence.common.dto.ApiResponse;
import com.prism.productintelligence.common.dto.PageResponse;
import com.prism.productintelligence.product.dto.*;
import com.prism.productintelligence.product.service.ExportService;
import com.prism.productintelligence.product.service.ProductIntelligenceService;
import com.prism.productintelligence.product.service.ProductService;
import jakarta.validation.Valid;
import org.springframework.data.domain.Pageable;
import org.springframework.http.*;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;

import java.nio.charset.StandardCharsets;
import java.util.UUID;

@RestController
@RequestMapping
public class ProductController {

    private final ProductService productService;
    private final ProductIntelligenceService intelligenceService;
    private final ExportService exportService;

    public ProductController(ProductService productService,
                             ProductIntelligenceService intelligenceService,
                             ExportService exportService) {
        this.productService = productService;
        this.intelligenceService = intelligenceService;
        this.exportService = exportService;
    }

    // -------------------------------------------------------------------------
    // CRUD
    // -------------------------------------------------------------------------

    @PostMapping("/api/projects/{projectId}/products")
    @PreAuthorize("@tenantSecurity.canAccessProject(#projectId)")
    public ResponseEntity<ApiResponse<ProductResponse>> createProduct(
            @PathVariable UUID projectId,
            @Valid @RequestBody CreateProductRequest request) {
        ProductResponse response = productService.createProduct(projectId, request);
        return new ResponseEntity<>(ApiResponse.success("Product created successfully", response), HttpStatus.CREATED);
    }

    @GetMapping("/api/projects/{projectId}/products")
    @PreAuthorize("@tenantSecurity.canAccessProject(#projectId)")
    public ResponseEntity<ApiResponse<PageResponse<ProductSummaryResponse>>> getProjectProducts(
            @PathVariable UUID projectId, Pageable pageable) {
        PageResponse<ProductSummaryResponse> response = productService.getProjectProducts(projectId, pageable);
        return ResponseEntity.ok(ApiResponse.success(response));
    }

    @GetMapping("/api/products/{productId}")
    @PreAuthorize("@tenantSecurity.canAccessProduct(#productId)")
    public ResponseEntity<ApiResponse<ProductResponse>> getProduct(@PathVariable UUID productId) {
        ProductResponse response = productService.getProduct(productId);
        return ResponseEntity.ok(ApiResponse.success(response));
    }

    @PatchMapping("/api/products/{productId}")
    @PreAuthorize("@tenantSecurity.canAccessProduct(#productId)")
    public ResponseEntity<ApiResponse<ProductResponse>> updateProduct(
            @PathVariable UUID productId, @RequestBody UpdateProductRequest request) {
        ProductResponse response = productService.updateProduct(productId, request);
        return ResponseEntity.ok(ApiResponse.success("Product updated successfully", response));
    }

    @DeleteMapping("/api/products/{productId}")
    @PreAuthorize("@tenantSecurity.canAccessProduct(#productId)")
    public ResponseEntity<ApiResponse<Void>> deleteProduct(@PathVariable UUID productId) {
        productService.deleteProduct(productId);
        return ResponseEntity.ok(ApiResponse.success("Product deleted successfully", null));
    }

    // -------------------------------------------------------------------------
    // Intelligence
    // -------------------------------------------------------------------------

    @GetMapping("/api/products/{productId}/intelligence")
    @PreAuthorize("@tenantSecurity.canAccessProduct(#productId)")
    public ResponseEntity<ApiResponse<ProductIntelligenceResponse>> getProductIntelligence(
            @PathVariable UUID productId) {
        ProductIntelligenceResponse intelligence = intelligenceService.getProductIntelligence(productId);
        return ResponseEntity.ok(ApiResponse.success(intelligence));
    }

    // -------------------------------------------------------------------------
    // Export
    // -------------------------------------------------------------------------

    @GetMapping("/api/products/{productId}/export")
    @PreAuthorize("@tenantSecurity.canAccessProduct(#productId)")
    public ResponseEntity<?> exportProduct(
            @PathVariable UUID productId,
            @RequestParam(value = "format", defaultValue = "json") String format) {

        if ("csv".equalsIgnoreCase(format)) {
            String csv = exportService.exportAsCsv(productId);
            byte[] csvBytes = csv.getBytes(StandardCharsets.UTF_8);
            HttpHeaders headers = new HttpHeaders();
            headers.setContentType(MediaType.parseMediaType("text/csv"));
            headers.setContentDisposition(ContentDisposition.attachment()
                    .filename("product-" + productId + ".csv")
                    .build());
            return new ResponseEntity<>(csvBytes, headers, HttpStatus.OK);
        } else {
            ProductIntelligenceResponse intelligence = exportService.exportAsJson(productId);
            return ResponseEntity.ok(ApiResponse.success(intelligence));
        }
    }
}
