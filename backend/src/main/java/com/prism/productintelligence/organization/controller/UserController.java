package com.prism.productintelligence.organization.controller;

import com.prism.productintelligence.organization.dto.CreateUserRequest;
import com.prism.productintelligence.organization.entity.User;
import com.prism.productintelligence.organization.service.UserService;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/users")
public class UserController {

    private final UserService userService;

    public UserController(UserService userService) {
        this.userService = userService;
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public User createUser(@RequestBody CreateUserRequest request) {
        return userService.createUser(request);
    }
}
