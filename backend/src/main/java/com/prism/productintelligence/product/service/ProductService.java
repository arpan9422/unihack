package com.prism.productintelligence.product.service;

import com.prism.productintelligence.attribute.entity.ProductAttribute;
import com.prism.productintelligence.attribute.repository.ProductAttributeRepository;
import com.prism.productintelligence.common.dto.PageResponse;
import com.prism.productintelligence.common.exception.ResourceNotFoundException;
import com.prism.productintelligence.enums.AttributeStatus;
import com.prism.productintelligence.enums.ValidationStatus;
import com.prism.productintelligence.product.dto.CsvImportResult;
import com.prism.productintelligence.product.dto.CreateProductRequest;
import com.prism.productintelligence.product.dto.ProductResponse;
import com.prism.productintelligence.product.dto.ProductSummaryResponse;
import com.prism.productintelligence.product.dto.UpdateProductRequest;
import com.prism.productintelligence.product.entity.Product;
import com.prism.productintelligence.product.repository.ProductRepository;
import com.prism.productintelligence.project.repository.ProjectRepository;
import org.apache.commons.csv.CSVFormat;
import org.apache.commons.csv.CSVParser;
import org.apache.commons.csv.CSVRecord;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;

import java.io.InputStreamReader;
import java.io.Reader;
import java.nio.charset.StandardCharsets;
import java.util.*;

@Service
public class ProductService {

    private static final Logger logger = LoggerFactory.getLogger(ProductService.class);

    // Standard CSV column names (case-insensitive matching)
    private static final Set<String> STANDARD_COLUMNS = Set.of(
            "product name", "brand", "manufacturer", "model number",
            "category", "description", "sku", "sku_or_id", "sku/id"
    );

    private final ProductRepository productRepository;
    private final ProjectRepository projectRepository;
    private final ProductAttributeRepository attributeRepository;

    public ProductService(ProductRepository productRepository,
                          ProjectRepository projectRepository,
                          ProductAttributeRepository attributeRepository) {
        this.productRepository = productRepository;
        this.projectRepository = projectRepository;
        this.attributeRepository = attributeRepository;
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
     * Import products from a CSV file. Standard columns populate Product fields;
     * extra columns become ProductAttribute entities with DRAFT status.
     */
    @Transactional
    public CsvImportResult importProductsFromCsv(UUID projectId, MultipartFile file) {
        projectRepository.findById(projectId)
                .orElseThrow(() -> new ResourceNotFoundException("Project not found: " + projectId));

        CsvImportResult result = new CsvImportResult();
        List<UUID> createdIds = new ArrayList<>();
        List<String> warnings = new ArrayList<>();
        int attributesCreated = 0;
        int rowsSkipped = 0;

        try (Reader reader = new InputStreamReader(file.getInputStream(), StandardCharsets.UTF_8);
             CSVParser parser = CSVFormat.DEFAULT.builder()
                     .setHeader()
                     .setSkipHeaderRecord(true)
                     .setIgnoreHeaderCase(true)
                     .setTrim(true)
                     .build()
                     .parse(reader)) {

            Map<String, Integer> headerMap = parser.getHeaderMap();

            // Identify which headers are "extra" (dynamic attributes)
            List<String> extraColumns = new ArrayList<>();
            for (String header : headerMap.keySet()) {
                if (!STANDARD_COLUMNS.contains(header.toLowerCase().trim())) {
                    extraColumns.add(header);
                }
            }

            int rowNum = 0;
            for (CSVRecord record : parser) {
                rowNum++;
                String productName = getField(record, "Product Name");
                if (productName == null || productName.isBlank()) {
                    warnings.add("Row " + rowNum + ": skipped — missing Product Name");
                    rowsSkipped++;
                    continue;
                }

                Product product = new Product();
                product.setProjectId(projectId);
                product.setProductName(productName);
                product.setBrand(getField(record, "Brand"));
                product.setManufacturer(getField(record, "Manufacturer"));
                product.setModelNumber(getField(record, "Model Number"));
                product.setCategory(getField(record, "Category"));
                product.setDescription(getField(record, "Description"));
                // Handle multiple possible SKU column names
                String sku = getField(record, "SKU");
                if (sku == null) sku = getField(record, "SKU_OR_ID");
                if (sku == null) sku = getField(record, "SKU/ID");
                product.setSkuOrId(sku);

                product = productRepository.save(product);
                createdIds.add(product.getId());

                // Save extra columns as DRAFT attributes
                for (String col : extraColumns) {
                    String value = getField(record, col);
                    if (value != null && !value.isBlank()) {
                        ProductAttribute attr = new ProductAttribute();
                        attr.setProductId(product.getId());
                        attr.setAttributeName(col);
                        attr.setNormalizedName(col.toLowerCase().replaceAll("[^a-z0-9]+", "_"));
                        attr.setValueText(value);
                        attr.setStatus(AttributeStatus.DRAFT);
                        attr.setValidationStatus(ValidationStatus.NOT_CHECKED);
                        attributeRepository.save(attr);
                        attributesCreated++;
                    }
                }
            }

            result.setTotalRows(rowNum);
        } catch (Exception e) {
            logger.error("CSV import failed for project {}: {}", projectId, e.getMessage(), e);
            throw new RuntimeException("Failed to parse CSV file: " + e.getMessage(), e);
        }

        result.setProductsCreated(createdIds.size());
        result.setRowsSkipped(rowsSkipped);
        result.setAttributesCreated(attributesCreated);
        result.setProductIds(createdIds);
        result.setWarnings(warnings);

        logger.info("CSV import for project {}: {} products, {} attributes, {} skipped",
                projectId, createdIds.size(), attributesCreated, rowsSkipped);
        return result;
    }

    /**
     * Safely get a field from a CSVRecord by header name, returning null if not present.
     */
    private String getField(CSVRecord record, String header) {
        try {
            String val = record.get(header);
            return (val != null && !val.isBlank()) ? val.trim() : null;
        } catch (IllegalArgumentException e) {
            return null;
        }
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
