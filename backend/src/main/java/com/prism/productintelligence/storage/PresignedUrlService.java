package com.prism.productintelligence.storage;

import org.springframework.stereotype.Service;

import java.time.Duration;

@Service
public class PresignedUrlService {

    public String generateUploadUrl(String objectKey, Duration expiration) {
        // TODO: Generate S3 presigned upload URL
        return "https://s3.amazonaws.com/presigned-upload/" + objectKey;
    }

    public String generateDownloadUrl(String objectKey, Duration expiration) {
        // TODO: Generate S3 presigned download URL
        return "https://s3.amazonaws.com/presigned-download/" + objectKey;
    }
}
