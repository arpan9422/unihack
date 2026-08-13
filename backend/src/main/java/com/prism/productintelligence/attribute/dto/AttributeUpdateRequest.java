package com.prism.productintelligence.attribute.dto;

import com.prism.productintelligence.enums.AttributeStatus;

public class AttributeUpdateRequest {

    private String valueText;
    private Double valueNumber;
    private String valueUnit;
    private AttributeStatus status;

    public String getValueText() {
        return valueText;
    }

    public void setValueText(String valueText) {
        this.valueText = valueText;
    }

    public Double getValueNumber() {
        return valueNumber;
    }

    public void setValueNumber(Double valueNumber) {
        this.valueNumber = valueNumber;
    }

    public String getValueUnit() {
        return valueUnit;
    }

    public void setValueUnit(String valueUnit) {
        this.valueUnit = valueUnit;
    }

    public AttributeStatus getStatus() {
        return status;
    }

    public void setStatus(AttributeStatus status) {
        this.status = status;
    }
}
