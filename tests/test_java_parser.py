"""Tests for Java/Spring parsing."""

from pathlib import Path

from analyzer.java_parser import parse_java_file

SAMPLE_CONTROLLER = '''
package com.example.sakila.controller;

import org.springframework.web.bind.annotation.*;
import org.springframework.security.access.annotation.Secured;

@RestController
@RequestMapping("/api/v1/actors")
public class ActorController {

    @GetMapping("/{actorId}")
    @Secured("ROLE_USER")
    public ActorResponse getActor(Long actorId) {
        if (actorId == null) {
            return null;
        }
        return service.findById(actorId);
    }

    @PostMapping
    public ActorResponse createActor(@RequestBody ActorRequest request) {
        return service.create(request);
    }
}
'''

SAMPLE_ENUM = '''
package com.example.sakila.constant;

public enum FilmRating {
    G("G"),
    PG("PG"),
    PG_13("PG-13"),
    R("R"),
    NC_17("NC-17");

    private final String rating;

    FilmRating(String rating) {
        this.rating = rating;
    }

    public String getRating() {
        return rating;
    }

    @Override
    public boolean equals(Object o) {
        return super.equals(o);
    }
}
'''

SAMPLE_DTO = '''
package com.example.sakila.dto;

public class ActorDto {
    private Long id;
    private String name;

    @Override
    public boolean equals(Object o) {
        if (this == o) return true;
        return false;
    }

    @Override
    public int hashCode() {
        return 0;
    }
}
'''


def test_parse_spring_controller(tmp_path: Path) -> None:
    repo_root = tmp_path
    java_file = tmp_path / "src" / "ActorController.java"
    java_file.parent.mkdir(parents=True)
    java_file.write_text(SAMPLE_CONTROLLER, encoding="utf-8")

    classes = parse_java_file(java_file, repo_root)
    assert len(classes) == 1

    controller = classes[0]
    assert controller["name"] == "ActorController"
    assert controller["class_type"] == "controller"
    assert controller["class_level_mapping"] == "/api/v1/actors"
    assert "@" not in controller["annotations"]

    methods = controller["methods"]
    get_method = next(m for m in methods if m["name"] == "getActor")
    assert get_method["http_method"] == "GET"
    assert get_method["path"] == "/{actorId}"
    assert get_method["full_path"] == "/api/v1/actors/{actorId}"
    assert "ROLE_USER" in get_method["security_roles"]
    assert all(ann != "@" for ann in get_method["annotations"])

    post_method = next(m for m in methods if m["name"] == "createActor")
    assert post_method["http_method"] == "POST"
    assert post_method["full_path"] == "/api/v1/actors"


def test_enum_constants_are_not_parsed_as_methods(tmp_path: Path) -> None:
    repo_root = tmp_path
    java_file = tmp_path / "FilmRating.java"
    java_file.write_text(SAMPLE_ENUM, encoding="utf-8")

    classes = parse_java_file(java_file, repo_root)
    assert len(classes) == 1
    enum_cls = classes[0]
    assert enum_cls["class_type"] == "enum"

    method_names = {m["name"] for m in enum_cls["methods"]}
    assert "G" not in method_names
    assert "PG" not in method_names
    assert "PG_13" not in method_names
    assert "NC_17" not in method_names
    assert "equals" not in method_names
    assert "getRating" in method_names


def test_dto_boilerplate_methods_filtered(tmp_path: Path) -> None:
    repo_root = tmp_path
    java_file = tmp_path / "ActorDto.java"
    java_file.write_text(SAMPLE_DTO, encoding="utf-8")

    classes = parse_java_file(java_file, repo_root)
    assert classes[0]["class_type"] == "dto"
    method_names = {m["name"] for m in classes[0]["methods"]}
    assert "equals" not in method_names
    assert "hashCode" not in method_names
