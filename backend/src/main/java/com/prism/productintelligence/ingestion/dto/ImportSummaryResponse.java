package com.prism.productintelligence.ingestion.dto;

import java.util.List;
import java.util.UUID;

public class ImportSummaryResponse {

    private int totalRows;
    private int importedCount;
    private int skippedCount;
    private int errorCount;
    private int attributesCreated;
    private List<UUID> productIds;
    private List<String> warnings;

    public int getTotalRows() { return totalRows; }
    public void setTotalRows(int totalRows) { this.totalRows = totalRows; }

    public int getImportedCount() { return importedCount; }
    public void setImportedCount(int importedCount) { this.importedCount = importedCount; }

    public int getSkippedCount() { return skippedCount; }
    public void setSkippedCount(int skippedCount) { this.skippedCount = skippedCount; }

    public int getErrorCount() { return errorCount; }
    public void setErrorCount(int errorCount) { this.errorCount = errorCount; }

    public int getAttributesCreated() { return attributesCreated; }
    public void setAttributesCreated(int attributesCreated) { this.attributesCreated = attributesCreated; }

    public List<UUID> getProductIds() { return productIds; }
    public void setProductIds(List<UUID> productIds) { this.productIds = productIds; }

    public List<String> getWarnings() { return warnings; }
    public void setWarnings(List<String> warnings) { this.warnings = warnings; }
}
