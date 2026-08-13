package com.prism.productintelligence.export.service;

import com.prism.productintelligence.export.mapper.DeliveryFormatMapper;
import org.springframework.stereotype.Service;

@Service
public class ExportMappingService {

    private final DeliveryFormatMapper deliveryFormatMapper;

    public ExportMappingService(DeliveryFormatMapper deliveryFormatMapper) {
        this.deliveryFormatMapper = deliveryFormatMapper;
    }
}
