package com.prism.productintelligence.storage;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import software.amazon.awssdk.core.ResponseBytes;
import software.amazon.awssdk.services.s3.S3Client;
import software.amazon.awssdk.services.s3.model.GetObjectRequest;
import software.amazon.awssdk.services.s3.model.GetObjectResponse;

import java.nio.charset.StandardCharsets;

@Service
public class S3StorageService {

    private final S3Client s3Client;
    
    @Value("${S3_BUCKET:unihack-prism}")
    private String bucketName;

    public S3StorageService(S3Client s3Client) {
        this.s3Client = s3Client;
    }

    public String getFileAsString(String key) {
        GetObjectRequest request = GetObjectRequest.builder()
                .bucket(bucketName)
                .key(key)
                .build();

        ResponseBytes<GetObjectResponse> response = s3Client.getObjectAsBytes(request);
        return new String(response.asByteArray(), StandardCharsets.UTF_8);
    }

    public S3ObjectMetadata uploadFile(String key, byte[] content, String contentType) {
        // TODO: Store byte array into S3 bucket
        S3ObjectMetadata metadata = new S3ObjectMetadata();
        metadata.setKey(key);
        metadata.setContentType(contentType);
        metadata.setContentLength(content.length);
        return metadata;
    }
}
