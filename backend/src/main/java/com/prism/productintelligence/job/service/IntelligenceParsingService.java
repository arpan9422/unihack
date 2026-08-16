package com.prism.productintelligence.job.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.prism.productintelligence.ai.dto.AiResultPayload;
import com.prism.productintelligence.attribute.entity.ProductAttribute;
import com.prism.productintelligence.attribute.repository.ProductAttributeRepository;
import com.prism.productintelligence.conflict.entity.Conflict;
import com.prism.productintelligence.conflict.entity.ConflictCandidate;
import com.prism.productintelligence.conflict.repository.ConflictCandidateRepository;
import com.prism.productintelligence.conflict.repository.ConflictRepository;
import com.prism.productintelligence.document.entity.Document;
import com.prism.productintelligence.document.repository.DocumentRepository;
import com.prism.productintelligence.enums.*;
import com.prism.productintelligence.evidence.entity.AttributeEvidence;
import com.prism.productintelligence.evidence.repository.AttributeEvidenceRepository;
import com.prism.productintelligence.job.entity.Job;
import com.prism.productintelligence.product.entity.Product;
import com.prism.productintelligence.product.repository.ProductRepository;
import com.prism.productintelligence.source.entity.Source;
import com.prism.productintelligence.source.repository.SourceRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

@Service
public class IntelligenceParsingService {

    private static final Logger logger = LoggerFactory.getLogger(IntelligenceParsingService.class);

    private final ProductRepository productRepository;
    private final SourceRepository sourceRepository;
    private final DocumentRepository documentRepository;
    private final ProductAttributeRepository attributeRepository;
    private final AttributeEvidenceRepository evidenceRepository;
    private final ConflictRepository conflictRepository;
    private final ConflictCandidateRepository candidateRepository;
    private final ObjectMapper objectMapper;

    public IntelligenceParsingService(ProductRepository productRepository,
                                      SourceRepository sourceRepository,
                                      DocumentRepository documentRepository,
                                      ProductAttributeRepository attributeRepository,
                                      AttributeEvidenceRepository evidenceRepository,
                                      ConflictRepository conflictRepository,
                                      ConflictCandidateRepository candidateRepository,
                                      ObjectMapper objectMapper) {
        this.productRepository = productRepository;
        this.sourceRepository = sourceRepository;
        this.documentRepository = documentRepository;
        this.attributeRepository = attributeRepository;
        this.evidenceRepository = evidenceRepository;
        this.conflictRepository = conflictRepository;
        this.candidateRepository = candidateRepository;
        this.objectMapper = objectMapper;
    }

    /**
     * Parses the AI result JSON and persists all intelligence entities.
     * Called within the caller's @Transactional boundary — any exception rolls back the whole operation.
     */
    public void parseAndSaveResult(Job job, Product product, String resultJson) {
        try {
            AiResultPayload payload = objectMapper.readValue(resultJson, AiResultPayload.class);

            // 1. Update Product overall confidence
            if (payload.getOverallConfidence() != null) {
                product.setOverallConfidence(payload.getOverallConfidence());
                productRepository.save(product);
            }

            Map<String, UUID> sourceIdMap = new HashMap<>();
            Map<String, UUID> documentIdMap = new HashMap<>();

            // 2. Save Sources and Documents
            if (payload.getSources() != null) {
                for (AiResultPayload.SourceDto sourceDto : payload.getSources()) {
                    Source source = new Source();
                    source.setProductId(product.getId());
                    source.setJobId(job.getId());
                    source.setSourceType(parseEnum(SourceType.class, sourceDto.getSourceType(), SourceType.MANUFACTURER_WEBSITE));
                    source.setUrl(sourceDto.getUrl() != null ? sourceDto.getUrl() : "unknown");
                    source.setName(sourceDto.getName());
                    source.setTrustScore(sourceDto.getTrustScore());
                    source = sourceRepository.save(source);

                    if (sourceDto.getSourceId() != null) {
                        sourceIdMap.put(sourceDto.getSourceId(), source.getId());
                    }

                    if (sourceDto.getDocuments() != null) {
                        for (AiResultPayload.DocumentDto docDto : sourceDto.getDocuments()) {
                            Document doc = new Document();
                            doc.setProductId(product.getId());   // NOT NULL in DB
                            doc.setSourceId(source.getId());
                            doc.setDocumentType(parseEnum(DocumentType.class, docDto.getDocumentType(), DocumentType.HTML_PAGE));
                            doc.setUrl(docDto.getUrl());
                            doc.setStatus(DocumentStatus.PARSED);
                            // file_name is NOT NULL in DB — derive from URL or docId
                            String rawUrl = docDto.getUrl();
                            String fileName = (rawUrl != null && !rawUrl.isEmpty())
                                    ? rawUrl.substring(rawUrl.lastIndexOf('/') + 1)
                                    : (docDto.getDocumentId() != null ? docDto.getDocumentId() : "document");
                            doc.setFileName(fileName.isEmpty() ? "document" : fileName);
                            doc = documentRepository.save(doc);

                            if (docDto.getDocumentId() != null) {
                                documentIdMap.put(docDto.getDocumentId(), doc.getId());
                            }
                        }
                    }
                }
            }

            // 3. Save Attributes and Evidence
            if (payload.getAttributes() != null) {
                for (AiResultPayload.AttributeDto attrDto : payload.getAttributes()) {
                    ProductAttribute attr = new ProductAttribute();
                    attr.setProductId(product.getId());
                    attr.setJobId(job.getId());
                    attr.setAttributeName(attrDto.getAttributeName());
                    attr.setNormalizedName(attrDto.getNormalizedName() != null
                            ? attrDto.getNormalizedName() : attrDto.getAttributeName());
                    attr.setValueText(attrDto.getValueText());
                    attr.setValueNumber(attrDto.getValueNumber());
                    attr.setValueUnit(attrDto.getValueUnit());
                    attr.setValueJson(attrDto.getValueJson());
                    attr.setStatus(parseEnum(AttributeStatus.class, attrDto.getStatus(), AttributeStatus.UNVERIFIED));
                    attr.setConfidence(attrDto.getConfidence());
                    attr.setValidationStatus(parseEnum(ValidationStatus.class, attrDto.getValidationStatus(), ValidationStatus.NOT_CHECKED));
                    attr = attributeRepository.save(attr);

                    if (attrDto.getEvidence() != null) {
                        for (AiResultPayload.EvidenceDto evDto : attrDto.getEvidence()) {
                            AttributeEvidence ev = new AttributeEvidence();
                            ev.setAttributeId(attr.getId());
                            ev.setSourceId(sourceIdMap.get(evDto.getSourceId()));
                            ev.setDocumentId(documentIdMap.get(evDto.getDocumentId()));
                            ev.setJobId(job.getId());
                            ev.setPageNumber(evDto.getPageNumber());
                            ev.setSnippet(evDto.getSnippet());
                            ev.setExtractionMethod(parseEnum(ExtractionMethod.class, evDto.getExtractionMethod(), ExtractionMethod.LLM_INFERENCE));
                            ev.setConfidence(evDto.getConfidence());
                            evidenceRepository.save(ev);
                        }
                    }
                }
            }

            // 4. Save Conflicts and Candidates
            if (payload.getConflicts() != null) {
                for (AiResultPayload.ConflictDto conflictDto : payload.getConflicts()) {
                    Conflict conflict = new Conflict();
                    conflict.setProductId(product.getId());
                    conflict.setJobId(job.getId());
                    conflict.setAttributeName(conflictDto.getAttributeName());
                    conflict.setNormalizedName(conflictDto.getNormalizedName() != null
                            ? conflictDto.getNormalizedName() : conflictDto.getAttributeName());
                    conflict.setConflictType(parseEnum(ConflictType.class, conflictDto.getConflictType(), ConflictType.VALUE_MISMATCH));
                    conflict.setStatus(ConflictStatus.OPEN);
                    conflict.setDescription(conflictDto.getDescription());
                    conflict = conflictRepository.save(conflict);

                    if (conflictDto.getCandidates() != null) {
                        for (AiResultPayload.CandidateDto candDto : conflictDto.getCandidates()) {
                            ConflictCandidate cand = new ConflictCandidate();
                            cand.setConflictId(conflict.getId());
                            cand.setValueText(candDto.getValueText());
                            cand.setValueNumber(candDto.getValueNumber());
                            cand.setValueUnit(candDto.getValueUnit());
                            cand.setValueJson(candDto.getValueJson());
                            candidateRepository.save(cand);
                        }
                    }
                }
            }

            logger.info("Successfully parsed and saved AI result payload for Job {}", job.getId());

        } catch (Exception e) {
            logger.error("Failed to parse AI result payload for Job {}: {}", job.getId(), e.getMessage(), e);
            throw new RuntimeException("Error parsing AI result: " + e.getMessage(), e);
        }
    }

    /**
     * Safely parses a string into an enum constant, returning the fallback if the value
     * is null, blank, or not a recognised constant. This ensures unknown AI-generated
     * values never crash the whole parse.
     */
    private <T extends Enum<T>> T parseEnum(Class<T> enumClass, String value, T fallback) {
        if (value == null || value.isBlank()) return fallback;
        try {
            return Enum.valueOf(enumClass, value.trim().toUpperCase());
        } catch (IllegalArgumentException e) {
            logger.warn("Unknown {} value '{}' from AI — using fallback '{}'", enumClass.getSimpleName(), value, fallback);
            return fallback;
        }
    }
}
