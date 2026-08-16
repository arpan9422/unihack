package com.prism.productintelligence.product.dto;

import java.util.List;
import java.util.UUID;

/**
 * Response for bulk CSV import. Reports how many products
 * were created/skipped and lists the IDs of each newly created product.
 */
public class CsvImportResult {

    private int totalRows;
    private int productsCreated;
    private int rowsSkipped;
    private int attributesCreated;
    private List<UUID> productIds;
    private List<String> warnings;

    public int getTotalRows() { return totalRows; }
    public void setTotalRows(int totalRows) { this.totalRows = totalRows; }

    public int getProductsCreated() { return productsCreated; }
    public void setProductsCreated(int productsCreated) { this.productsCreated = productsCreated; }

    public int getRowsSkipped() { return rowsSkipped; }
    public void setRowsSkipped(int rowsSkipped) { this.rowsSkipped = rowsSkipped; }

    public int getAttributesCreated() { return attributesCreated; }
    public void setAttributesCreated(int attributesCreated) { this.attributesCreated = attributesCreated; }

    public List<UUID> getProductIds() { return productIds; }
    public void setProductIds(List<UUID> productIds) { this.productIds = productIds; }

    public List<String> getWarnings() { return warnings; }
    public void setWarnings(List<String> warnings) { this.warnings = warnings; }
}
