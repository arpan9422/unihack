package com.prism.productintelligence.ingestion.service;

import com.prism.productintelligence.attribute.entity.ProductAttribute;
import com.prism.productintelligence.attribute.repository.ProductAttributeRepository;
import com.prism.productintelligence.common.exception.ResourceNotFoundException;
import com.prism.productintelligence.enums.AttributeStatus;
import com.prism.productintelligence.enums.ValidationStatus;
import com.prism.productintelligence.ingestion.dto.ImportSummaryResponse;
import com.prism.productintelligence.product.entity.Product;
import com.prism.productintelligence.product.repository.ProductRepository;
import com.prism.productintelligence.project.repository.ProjectRepository;
import org.apache.commons.csv.CSVFormat;
import org.apache.commons.csv.CSVParser;
import org.apache.commons.csv.CSVRecord;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;

import java.io.InputStreamReader;
import java.io.Reader;
import java.nio.charset.StandardCharsets;
import java.util.*;

/**
 * Parses CSV uploads and bulk-creates Product records.
 * <p>
 * Standard columns (case-insensitive): Product Name, Brand, Manufacturer,
 * Model Number, Category, Description, SKU / SKU_OR_ID / SKU/ID.
 * <p>
 * Extra columns are saved as ProductAttribute entities with DRAFT status
 * so no user-supplied data is lost.
 */
@Service
public class CsvIngestionService {

    private static final Logger logger = LoggerFactory.getLogger(CsvIngestionService.class);

    private static final Set<String> STANDARD_COLUMNS = Set.of(
            "product name", "brand", "manufacturer", "model number",
            "category", "description", "sku", "sku_or_id", "sku/id"
    );

    private final ProjectRepository projectRepository;
    private final ProductRepository productRepository;
    private final ProductAttributeRepository attributeRepository;

    public CsvIngestionService(ProjectRepository projectRepository,
                               ProductRepository productRepository,
                               ProductAttributeRepository attributeRepository) {
        this.projectRepository = projectRepository;
        this.productRepository = productRepository;
        this.attributeRepository = attributeRepository;
    }

    @Transactional
    public ImportSummaryResponse processCsvFile(UUID projectId, MultipartFile file) {
        projectRepository.findById(projectId)
                .orElseThrow(() -> new ResourceNotFoundException("Project not found: " + projectId));

        ImportSummaryResponse result = new ImportSummaryResponse();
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

            // Identify extra (dynamic attribute) columns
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

        result.setImportedCount(createdIds.size());
        result.setSkippedCount(rowsSkipped);
        result.setErrorCount(0);
        result.setAttributesCreated(attributesCreated);
        result.setProductIds(createdIds);
        result.setWarnings(warnings);

        logger.info("CSV import for project {}: {} products, {} attributes, {} skipped",
                projectId, createdIds.size(), attributesCreated, rowsSkipped);
        return result;
    }

    private String getField(CSVRecord record, String header) {
        try {
            String val = record.get(header);
            return (val != null && !val.isBlank()) ? val.trim() : null;
        } catch (IllegalArgumentException e) {
            return null;
        }
    }
}
