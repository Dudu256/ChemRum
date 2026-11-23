"""Motor de química (GDD §2 e Roteiro Etapa 3).

Itens e receitas vêm de data/items.json e data/recipes.json, de modo que o
balanceamento das reações é feito sem mexer no código. O motor:
  * valida os arquivos ao carregar (erros de digitação aparecem na hora);
  * calcula as quantidades exigidas pela estequiometria (receitas de
    aplicação escalam pela quantidade de mols do alvo);
  * verifica se uma reação pode ocorrer e explica o motivo quando não pode;
  * executa a reação: consome reagentes, aplica o efeito e emite o som.
"""
import json
import math
import re
from dataclasses import dataclass, field

import config

SYNTHESIS = "synthesis"
APPLICATION = "application"
VALID_EFFECTS = {"heal", "armor"}

_SUBSCRIPT = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


def pretty_formula(text: str) -> str:
    """'Fe2(SO4)3' -> 'Fe₂(SO₄)₃'. Coeficientes (início do termo) não mudam."""
    return re.sub(r"(?<=[A-Za-z)])(\d+)", lambda m: m.group(1).translate(_SUBSCRIPT), text)


def _load_json(path):
    with open(path, encoding="utf-8") as file:
        return json.load(file)


# ----------------------------------------------------------------------
# Itens e inventário
# ----------------------------------------------------------------------
class ItemDatabase:
    def __init__(self, path=config.ITEMS_FILE):
        data = _load_json(path)
        self.items = data["items"]
        self.sources = data["sources"]
        for item_id, item in self.items.items():
            if item.get("class") not in config.REAGENT_CLASS_COLORS:
                raise ValueError(f"items.json: classe inválida em '{item_id}'")
        for source_id, source in self.sources.items():
            for item_id in source["gives"]:
                if item_id not in self.items:
                    raise ValueError(f"items.json: fonte '{source_id}' fornece item desconhecido '{item_id}'")

    def item(self, item_id: str) -> dict:
        return self.items[item_id]

    def name(self, item_id: str) -> str:
        return self.items[item_id]["name"]

    def formula(self, item_id: str) -> str:
        return pretty_formula(self.items[item_id]["formula"])

    def item_class(self, item_id: str) -> str:
        return self.items[item_id]["class"]

    def is_tool(self, item_id: str) -> bool:
        return self.items[item_id].get("tool", False)

    def source(self, source_id: str) -> dict:
        return self.sources[source_id]


class Inventory:
    def __init__(self, items: ItemDatabase):
        self.items = items
        self.counts = {}  # dict mantém a ordem de coleta

    def count(self, item_id: str) -> int:
        return self.counts.get(item_id, 0)

    def add(self, item_id: str, amount: int = 1) -> int:
        """Adiciona e devolve quanto realmente entrou (utensílios: no máximo 1)."""
        if self.items.is_tool(item_id):
            amount = min(amount, 1 - self.count(item_id))
        if amount <= 0:
            return 0
        self.counts[item_id] = self.count(item_id) + amount
        return amount

    def remove(self, item_id: str, amount: int) -> None:
        if self.count(item_id) < amount:
            raise ValueError(f"Inventário sem {amount}x {item_id}")
        self.counts[item_id] -= amount
        if self.counts[item_id] == 0:
            del self.counts[item_id]

    def missing(self, requirements: dict) -> dict:
        return {
            item_id: amount - self.count(item_id)
            for item_id, amount in requirements.items()
            if self.count(item_id) < amount
        }

    def entries(self):
        return list(self.counts.items())


# ----------------------------------------------------------------------
# Receitas
# ----------------------------------------------------------------------
@dataclass
class Recipe:
    id: str
    name: str
    type: str
    equation: str
    principle: str
    reagents: dict
    tools: list = field(default_factory=list)
    target: str = None
    target_name: str = None
    effect: dict = field(default_factory=dict)
    sound_radius: float = 0.0

    @classmethod
    def from_dict(cls, data: dict) -> "Recipe":
        fields = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**fields)

    @property
    def is_application(self) -> bool:
        return self.type == APPLICATION

    @property
    def pretty_equation(self) -> str:
        return pretty_formula(self.equation)


@dataclass
class ReactionCheck:
    ok: bool
    reason: str
    requirements: dict
    missing: dict


class ChemistryEngine:
    def __init__(self, items: ItemDatabase = None, recipes_path=config.RECIPES_FILE):
        self.items = items or ItemDatabase()
        self.recipes = [Recipe.from_dict(d) for d in _load_json(recipes_path)["recipes"]]
        self._validate()

    def _validate(self) -> None:
        ids = set()
        for recipe in self.recipes:
            where = f"recipes.json ('{recipe.id}')"
            if recipe.id in ids:
                raise ValueError(f"{where}: id repetido")
            ids.add(recipe.id)
            if recipe.type not in (SYNTHESIS, APPLICATION):
                raise ValueError(f"{where}: type deve ser '{SYNTHESIS}' ou '{APPLICATION}'")
            for item_id in list(recipe.reagents) + list(recipe.tools):
                if item_id not in self.items.items:
                    raise ValueError(f"{where}: item desconhecido '{item_id}'")
            for tool in recipe.tools:
                if not self.items.is_tool(tool):
                    raise ValueError(f"{where}: '{tool}' não é utensílio")
            if recipe.is_application and not (recipe.target and recipe.target_name):
                raise ValueError(f"{where}: receita de aplicação precisa de target e target_name")
            if not recipe.is_application:
                if not recipe.effect:
                    raise ValueError(f"{where}: síntese sem efeito")
                if not set(recipe.effect) <= VALID_EFFECTS:
                    raise ValueError(f"{where}: efeito inválido {recipe.effect}")

    # ------------------------------------------------------------------
    # Consultas
    # ------------------------------------------------------------------
    def recipe(self, recipe_id: str) -> Recipe:
        return next(r for r in self.recipes if r.id == recipe_id)

    def recipes_for_target(self, target_kind: str):
        return [r for r in self.recipes if r.is_application and r.target == target_kind]

    def requirements(self, recipe: Recipe, target=None) -> dict:
        """Quantidades exigidas; aplicações escalam pelos mols do alvo."""
        if recipe.is_application and target is not None:
            return {item: math.ceil(qty * target.amount) for item, qty in recipe.reagents.items()}
        return dict(recipe.reagents)

    def check(self, recipe: Recipe, player, inventory: Inventory, target=None) -> ReactionCheck:
        if recipe.is_application:
            target_ok = target is not None and target.kind == recipe.target and target.reactive
            requirements = self.requirements(recipe, target if target_ok else None)
        else:
            target_ok = True
            requirements = self.requirements(recipe)

        missing = inventory.missing(requirements)
        missing.update(inventory.missing({tool: 1 for tool in recipe.tools}))
        if missing:
            listed = ", ".join(f"{qty}x {self.items.formula(i)}" for i, qty in missing.items())
            return ReactionCheck(False, f"Faltam: {listed}", requirements, missing)
        if not target_ok:
            return ReactionCheck(False, f"Aproxime-se de: {recipe.target_name}", requirements, missing)
        if recipe.effect.get("heal") and player.life >= player.max_life:
            return ReactionCheck(False, "Vida já está cheia", requirements, missing)
        if recipe.effect.get("armor") and player.armor >= player.max_armor:
            return ReactionCheck(False, "Armadura já está completa", requirements, missing)
        return ReactionCheck(True, "Pronto", requirements, missing)

    def best_recipe_for(self, target, player, inventory: Inventory):
        """Primeira receita viável para o alvo; senão None e a lista de necessidades."""
        options = self.recipes_for_target(target.kind)
        for recipe in options:
            if self.check(recipe, player, inventory, target).ok:
                return recipe, None
        needs = " ou ".join(
            " + ".join(f"{qty}x {self.items.formula(i)}" for i, qty in self.requirements(r, target).items())
            for r in options
        )
        return None, f"{target.label} precisa de {needs}" if options else "Nenhuma reação conhecida"

    # ------------------------------------------------------------------
    # Execução
    # ------------------------------------------------------------------
    def perform(self, recipe: Recipe, player, inventory: Inventory, acoustics, target=None) -> str:
        result = self.check(recipe, player, inventory, target)
        if not result.ok:
            raise ValueError(result.reason)

        for item_id, qty in result.requirements.items():
            inventory.remove(item_id, qty)

        if recipe.is_application:
            target.react(recipe)
            origin = target.pos
        else:
            player.heal(recipe.effect.get("heal", 0))
            player.add_armor(recipe.effect.get("armor", 0))
            origin = player.pos

        if recipe.sound_radius > 0:
            acoustics.emit(origin, recipe.sound_radius, "reacao")
        return f"{recipe.name}: {recipe.pretty_equation}"
