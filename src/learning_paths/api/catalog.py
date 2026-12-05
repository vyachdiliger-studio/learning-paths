"""The skill graph and the built-in goal templates."""

from fastapi import APIRouter

from learning_paths.api.deps import CategoriesDep, GraphDep, TemplatesDep
from learning_paths.api.views import skill_ref
from learning_paths.schemas import CatalogSkill, TemplateOut, TemplateSkill

router = APIRouter(tags=["catalog"])


@router.get("/skills")
def list_skills(graph: GraphDep, categories: CategoriesDep) -> list[CatalogSkill]:
    return [
        CatalogSkill(
            id=skill.id,
            name=skill.name,
            parent_id=skill.parent_id,
            is_category=skill.id in categories,
        )
        for skill in sorted(graph.skills.values(), key=lambda s: s.name.lower())
    ]


@router.get("/templates")
def list_templates(graph: GraphDep, templates: TemplatesDep) -> list[TemplateOut]:
    return [
        TemplateOut(
            id=template.id,
            name=template.name,
            skills=[
                TemplateSkill(skill=skill_ref(graph, s.skill_id), level=s.level)
                for s in template.skills
            ],
        )
        for template in templates
    ]
