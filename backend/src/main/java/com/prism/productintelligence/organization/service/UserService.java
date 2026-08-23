package com.prism.productintelligence.organization.service;

import com.prism.productintelligence.organization.dto.CreateUserRequest;
import com.prism.productintelligence.organization.entity.User;
import com.prism.productintelligence.organization.repository.UserRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import java.util.UUID;

@Service
public class UserService {
    private final UserRepository userRepository;

    public UserService(UserRepository userRepository) {
        this.userRepository = userRepository;
    }

    @Transactional
    public User createUser(CreateUserRequest request) {
        // MVP: act as get-or-create to avoid duplicate key errors on repeated logins
        return userRepository.findByEmail(request.getEmail())
                .orElseGet(() -> {
                    User user = new User();
                    // Allow syncing explicit ID from Clerk
                    if (request.getId() != null) {
                        user.setId(request.getId());
                    }
                    user.setEmail(request.getEmail());
                    String fullName = "";
                    if (request.getFirstName() != null) fullName += request.getFirstName();
                    if (request.getLastName() != null) fullName += (fullName.isEmpty() ? "" : " ") + request.getLastName();
                    user.setName(fullName.isEmpty() ? null : fullName);
                    user.setAvatarUrl(request.getAvatarUrl());
                    
                    return userRepository.save(user);
                });
    }
}
