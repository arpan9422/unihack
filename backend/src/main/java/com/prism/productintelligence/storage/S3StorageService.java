package com.prism.productintelligence.storage;

import org.springframework.stereotype.Service;

@Service
public class S3StorageService {

    public S3ObjectMetadata uploadFile(String key, byte[] content, String contentType) {
        // TODO: Store byte array into S3 bucket
        S3ObjectMetadata metadata = new S3ObjectMetadata();
        metadata.setKey(key);
        metadata.setContentType(contentType);
        metadata.setContentLength(content.length);
        return metadata;
    }
}
