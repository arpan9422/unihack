package com.prism.productintelligence.product.service;

import com.prism.productintelligence.attribute.entity.ProductAttribute;
import com.prism.productintelligence.attribute.repository.ProductAttributeRepository;
import com.prism.productintelligence.common.exception.ResourceNotFoundException;
import com.prism.productintelligence.product.dto.ProductIntelligenceResponse;
import com.prism.productintelligence.product.entity.Product;
import com.prism.productintelligence.product.repository.ProductRepository;
import org.apache.commons.csv.CSVFormat;
import org.apache.commons.csv.CSVPrinter;
import org.springframework.stereotype.Service;

import java.io.IOException;
import java.io.StringWriter;
import java.util.*;
import java.util.stream.Collectors;

/**
 * Export service that generates CSV or JSON representations
 * of a product's intelligence data.
 */
@Service
public class ExportService {

    private final ProductRepository productRepository;
    private final ProductAttributeRepository attributeRepository;
    private final ProductIntelligenceService intelligenceService;

    // Standard product columns that always appear first in CSV export
    private static final List<String> STANDARD_COLUMNS = List.of(
            "Product Name", "Brand", "Manufacturer", "Model Number",
            "Category", "Description", "SKU/ID", "Status", "Overall Confidence"
    );

    public ExportService(ProductRepository productRepository,
                         ProductAttributeRepository attributeRepository,
                         ProductIntelligenceService intelligenceService) {
        this.productRepository = productRepository;
        this.attributeRepository = attributeRepository;
        this.intelligenceService = intelligenceService;
    }

    /**
     * Exports the full intelligence payload as JSON (delegates to ProductIntelligenceService).
     */
    public ProductIntelligenceResponse exportAsJson(UUID productId) {
        return intelligenceService.getProductIntelligence(productId);
    }

    /**
     * Exports the product and its verified/unverified attributes as a flat CSV row.
     * Standard product fields first, then dynamic attribute names as additional columns.
     */
    public String exportAsCsv(UUID productId) {
        Product product = productRepository.findById(productId)
                .orElseThrow(() -> new ResourceNotFoundException("Product not found"));

        List<ProductAttribute> attributes = attributeRepository.findByProductId(productId);

        // Collect unique dynamic attribute names (preserving insertion order)
        LinkedHashSet<String> dynamicColumns = attributes.stream()
                .map(ProductAttribute::getAttributeName)
                .collect(Collectors.toCollection(LinkedHashSet::new));

        // Build header: standard + dynamic
        List<String> allColumns = new ArrayList<>(STANDARD_COLUMNS);
        allColumns.addAll(dynamicColumns);

        StringWriter writer = new StringWriter();
        try (CSVPrinter printer = new CSVPrinter(writer, CSVFormat.DEFAULT.builder()
                .setHeader(allColumns.toArray(String[]::new))
                .build())) {

            List<Object> row = new ArrayList<>();
            // Standard fields
            row.add(product.getProductName());
            row.add(product.getBrand());
            row.add(product.getManufacturer());
            row.add(product.getModelNumber());
            row.add(product.getCategory());
            row.add(product.getDescription());
            row.add(product.getSkuOrId());
            row.add(product.getStatus() != null ? product.getStatus().name() : "");
            row.add(product.getOverallConfidence());

            // Dynamic attribute values — build lookup
            Map<String, String> attrValues = new LinkedHashMap<>();
            for (ProductAttribute attr : attributes) {
                String val;
                if (attr.getValueText() != null) {
                    val = attr.getValueText();
                } else if (attr.getValueNumber() != null) {
                    val = attr.getValueNumber().toString();
                    if (attr.getValueUnit() != null) {
                        val += " " + attr.getValueUnit();
                    }
                } else {
                    val = "";
                }
                attrValues.put(attr.getAttributeName(), val);
            }

            for (String col : dynamicColumns) {
                row.add(attrValues.getOrDefault(col, ""));
            }

            printer.printRecord(row);
        } catch (IOException e) {
            throw new RuntimeException("Failed to generate CSV export", e);
        }

        return writer.toString();
    }
}
