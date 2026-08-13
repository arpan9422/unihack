package com.prism.productintelligence.document.service;

import org.springframework.stereotype.Service;

import java.util.UUID;

@Service
public class DocumentStorageService {

    public String storeDocument(UUID productId, String fileName, byte[] content) {
        // TODO: Store document in object storage and return storage key
        return "storage-path/" + fileName;
    }
}
