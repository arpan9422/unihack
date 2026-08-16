package com.prism.productintelligence.product.service;

import com.prism.productintelligence.attribute.entity.ProductAttribute;
import com.prism.productintelligence.attribute.repository.ProductAttributeRepository;
import com.prism.productintelligence.common.exception.ResourceNotFoundException;
import com.prism.productintelligence.conflict.entity.Conflict;
import com.prism.productintelligence.conflict.entity.ConflictCandidate;
import com.prism.productintelligence.conflict.repository.ConflictCandidateRepository;
import com.prism.productintelligence.conflict.repository.ConflictRepository;
import com.prism.productintelligence.document.entity.Document;
import com.prism.productintelligence.document.repository.DocumentRepository;
import com.prism.productintelligence.evidence.entity.AttributeEvidence;
import com.prism.productintelligence.evidence.repository.AttributeEvidenceRepository;
import com.prism.productintelligence.job.dto.JobResponse;
import com.prism.productintelligence.job.entity.Job;
import com.prism.productintelligence.job.repository.JobRepository;
import com.prism.productintelligence.product.dto.ProductIntelligenceResponse;
import com.prism.productintelligence.product.entity.Product;
import com.prism.productintelligence.product.repository.ProductRepository;
import com.prism.productintelligence.source.entity.Source;
import com.prism.productintelligence.source.repository.SourceRepository;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

@Service
public class ProductIntelligenceService {

    private final ProductRepository productRepository;
    private final ProductAttributeRepository attributeRepository;
    private final AttributeEvidenceRepository evidenceRepository;
    private final SourceRepository sourceRepository;
    private final DocumentRepository documentRepository;
    private final ConflictRepository conflictRepository;
    private final ConflictCandidateRepository candidateRepository;
    private final JobRepository jobRepository;

    public ProductIntelligenceService(ProductRepository productRepository, ProductAttributeRepository attributeRepository, AttributeEvidenceRepository evidenceRepository, SourceRepository sourceRepository, DocumentRepository documentRepository, ConflictRepository conflictRepository, ConflictCandidateRepository candidateRepository, JobRepository jobRepository) {
        this.productRepository = productRepository;
        this.attributeRepository = attributeRepository;
        this.evidenceRepository = evidenceRepository;
        this.sourceRepository = sourceRepository;
        this.documentRepository = documentRepository;
        this.conflictRepository = conflictRepository;
        this.candidateRepository = candidateRepository;
        this.jobRepository = jobRepository;
    }

    public ProductIntelligenceResponse getProductIntelligence(UUID productId) {
        Product product = productRepository.findById(productId)
                .orElseThrow(() -> new ResourceNotFoundException("Product not found"));

        ProductIntelligenceResponse response = new ProductIntelligenceResponse();
        response.setProduct(product);

        // Fetch Latest Job
        if (product.getCurrentJobId() != null) {
            jobRepository.findById(product.getCurrentJobId()).ifPresent(job -> {
                JobResponse jobResp = new JobResponse();
                jobResp.setId(job.getId());
                jobResp.setProductId(job.getProductId());
                jobResp.setJobType(job.getJobType());
                jobResp.setStatus(job.getStatus());
                jobResp.setCurrentStage(job.getCurrentStage());
                jobResp.setProgress(job.getProgress());
                response.setLatestJob(jobResp);
            });
        }

        // Fetch Sources & Documents
        List<Source> sources = sourceRepository.findByProductId(productId);
        List<ProductIntelligenceResponse.SourceWithDocuments> sourcesResp = new ArrayList<>();
        for (Source source : sources) {
            List<Document> docs = documentRepository.findBySourceId(source.getId());
            sourcesResp.add(new ProductIntelligenceResponse.SourceWithDocuments(source, docs));
        }
        response.setSources(sourcesResp);

        // Fetch Attributes & Evidence
        List<ProductAttribute> attributes = attributeRepository.findByProductId(productId);
        List<ProductIntelligenceResponse.AttributeWithEvidence> attributesResp = new ArrayList<>();
        for (ProductAttribute attr : attributes) {
            List<AttributeEvidence> evidence = evidenceRepository.findByAttributeId(attr.getId());
            attributesResp.add(new ProductIntelligenceResponse.AttributeWithEvidence(attr, evidence));
        }
        response.setAttributes(attributesResp);

        // Fetch Conflicts & Candidates
        List<Conflict> conflicts = conflictRepository.findByProductId(productId);
        List<ProductIntelligenceResponse.ConflictWithCandidates> conflictsResp = new ArrayList<>();
        for (Conflict conflict : conflicts) {
            List<ConflictCandidate> candidates = candidateRepository.findByConflictId(conflict.getId());
            conflictsResp.add(new ProductIntelligenceResponse.ConflictWithCandidates(conflict, candidates));
        }
        response.setConflicts(conflictsResp);

        return response;
    }

    public List<ProductIntelligenceResponse.AttributeWithEvidence> getProductAttributes(UUID productId) {
        productRepository.findById(productId)
                .orElseThrow(() -> new ResourceNotFoundException("Product not found"));
        List<ProductAttribute> attributes = attributeRepository.findByProductId(productId);
        List<ProductIntelligenceResponse.AttributeWithEvidence> result = new ArrayList<>();
        for (ProductAttribute attr : attributes) {
            List<AttributeEvidence> evidence = evidenceRepository.findByAttributeId(attr.getId());
            result.add(new ProductIntelligenceResponse.AttributeWithEvidence(attr, evidence));
        }
        return result;
    }

    public List<ProductIntelligenceResponse.SourceWithDocuments> getProductSources(UUID productId) {
        productRepository.findById(productId)
                .orElseThrow(() -> new ResourceNotFoundException("Product not found"));
        List<Source> sources = sourceRepository.findByProductId(productId);
        List<ProductIntelligenceResponse.SourceWithDocuments> result = new ArrayList<>();
        for (Source source : sources) {
            List<Document> docs = documentRepository.findBySourceId(source.getId());
            result.add(new ProductIntelligenceResponse.SourceWithDocuments(source, docs));
        }
        return result;
    }

    public List<Document> getProductDocuments(UUID productId) {
        productRepository.findById(productId)
                .orElseThrow(() -> new ResourceNotFoundException("Product not found"));
        return documentRepository.findByProductId(productId);
    }
}
