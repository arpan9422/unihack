package com.prism.productintelligence.product.dto;

import com.prism.productintelligence.attribute.entity.ProductAttribute;
import com.prism.productintelligence.conflict.entity.Conflict;
import com.prism.productintelligence.conflict.entity.ConflictCandidate;
import com.prism.productintelligence.document.entity.Document;
import com.prism.productintelligence.evidence.entity.AttributeEvidence;
import com.prism.productintelligence.job.dto.JobResponse;
import com.prism.productintelligence.product.entity.Product;
import com.prism.productintelligence.source.entity.Source;

import java.util.List;
import java.util.Map;

public class ProductIntelligenceResponse {

    private Product product;
    private List<AttributeWithEvidence> attributes;
    private List<SourceWithDocuments> sources;
    private List<ConflictWithCandidates> conflicts;
    private JobResponse latestJob;

    public static class AttributeWithEvidence {
        private ProductAttribute attribute;
        private List<AttributeEvidence> evidence;
        
        public AttributeWithEvidence(ProductAttribute attribute, List<AttributeEvidence> evidence) {
            this.attribute = attribute;
            this.evidence = evidence;
        }

        public ProductAttribute getAttribute() { return attribute; }
        public void setAttribute(ProductAttribute attribute) { this.attribute = attribute; }
        public List<AttributeEvidence> getEvidence() { return evidence; }
        public void setEvidence(List<AttributeEvidence> evidence) { this.evidence = evidence; }
    }

    public static class SourceWithDocuments {
        private Source source;
        private List<Document> documents;

        public SourceWithDocuments(Source source, List<Document> documents) {
            this.source = source;
            this.documents = documents;
        }

        public Source getSource() { return source; }
        public void setSource(Source source) { this.source = source; }
        public List<Document> getDocuments() { return documents; }
        public void setDocuments(List<Document> documents) { this.documents = documents; }
    }

    public static class ConflictWithCandidates {
        private Conflict conflict;
        private List<ConflictCandidate> candidates;

        public ConflictWithCandidates(Conflict conflict, List<ConflictCandidate> candidates) {
            this.conflict = conflict;
            this.candidates = candidates;
        }

        public Conflict getConflict() { return conflict; }
        public void setConflict(Conflict conflict) { this.conflict = conflict; }
        public List<ConflictCandidate> getCandidates() { return candidates; }
        public void setCandidates(List<ConflictCandidate> candidates) { this.candidates = candidates; }
    }

    // Getters and Setters

    public Product getProduct() { return product; }
    public void setProduct(Product product) { this.product = product; }
    public List<AttributeWithEvidence> getAttributes() { return attributes; }
    public void setAttributes(List<AttributeWithEvidence> attributes) { this.attributes = attributes; }
    public List<SourceWithDocuments> getSources() { return sources; }
    public void setSources(List<SourceWithDocuments> sources) { this.sources = sources; }
    public List<ConflictWithCandidates> getConflicts() { return conflicts; }
    public void setConflicts(List<ConflictWithCandidates> conflicts) { this.conflicts = conflicts; }
    public JobResponse getLatestJob() { return latestJob; }
    public void setLatestJob(JobResponse latestJob) { this.latestJob = latestJob; }
}
