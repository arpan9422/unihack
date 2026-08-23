package com.prism.productintelligence.config;

import io.swagger.v3.oas.models.OpenAPI;
import io.swagger.v3.oas.models.info.Info;
import io.swagger.v3.oas.models.info.Contact;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

import io.swagger.v3.oas.models.security.SecurityRequirement;
import io.swagger.v3.oas.models.security.SecurityScheme;
import io.swagger.v3.oas.models.Components;

@Configuration
public class OpenApiConfig {

    @Bean
    public OpenAPI customOpenAPI() {
        return new OpenAPI()
                .info(new Info()
                        .title("PRISM Backend API")
                        .version("1.0")
                        .description("REST API documentation for the PRISM Product Intelligence System Backend.")
                        .contact(new Contact()
                                .name("PRISM Team")
                                .email("support@prism.com")))
                .components(new Components()
                        .addSecuritySchemes("X-User-Id", new SecurityScheme()
                                .type(SecurityScheme.Type.APIKEY)
                                .in(SecurityScheme.In.HEADER)
                                .name("X-User-Id")
                                .description("Authentication header for MVP. Provide any valid UUID (e.g., 123e4567-e89b-12d3-a456-426614174000)")))
                .addSecurityItem(new SecurityRequirement().addList("X-User-Id"));
    }
}
