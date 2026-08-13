package com.prism.productintelligence.common.exception;

public class AiBackendException extends RuntimeException {
    public AiBackendException(String message) {
        super(message);
    }

    public AiBackendException(String message, Throwable cause) {
        super(message, cause);
    }
}
