"""Motor de química (GDD §2 e Roteiro Etapa 3, revisado por descoberta).

Itens, alvos, receitas e misturas vêm de data/items.json e
data/recipes.json; o balanceamento é feito sem mexer no código.

O jogador nunca recebe a resposta pronta:
  * Obstáculos: a ficha de análise mostra a equação com uma lacuna. O
    jogador escolhe o reagente. Se acertar, a reação ocorre respeitando a
    estequiometria (pode ser parcial se faltar reagente). Se errar, gasta
    uma dose e acontece a química real daquele erro.
  * Bancada: mistura livre. Uma síntese só aparece no caderno depois de
    descoberta; antes disso o caderno mostra apenas o objetivo e uma pista.
"""
import json
import math
import re
from dataclasses import dataclass, field

import config
from src.entities.player import DamageType

SYNTHESIS = "synthesis"
APPLICATION = "application"
VALID_EFFECTS = {"heal", "armor", "gas_filter", "item"}
BLANK = "[?]"

_SUBSCRIPT = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


def pretty_formula(text: str) -> str:
    """'Fe2(SO4)3' -> 'Fe₂(SO₄)₃'. Coeficientes (início do termo) não mudam."""
    return re.sub(r"(?<=[A-Za-z)])(\d+)", lambda m: m.group(1).translate(_SUBSCRIPT), text)


def format_mol(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


def _load_json(path):
    with open(path, encoding="utf-8") as file:
        return json.load(file)


# ----------------------------------------------------------------------
# Itens, inventário e caderno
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

    def is_throwable(self, item_id: str) -> bool:
        """Itens de arremesso (garrafa de CO2): não aparecem na ficha de análise."""
        return self.items[item_id].get("throwable", False)

    def keep_on_wrong(self, item_id: str) -> bool:
        """Itens preciosos (ex.: carga de termita) não são gastos numa tentativa errada."""
        return self.items[item_id].get("keep_on_wrong", False)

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

    def reagents(self):
        """Itens consumíveis (sem utensílios), na ordem de coleta."""
        return [item_id for item_id in self.counts
                if not self.items.is_tool(item_id) and not self.items.is_throwable(item_id)]


class Notebook:
    """Caderno de reações: guarda o que o jogador já descobriu."""

    def __init__(self):
        self.discovered = set()

    def knows(self, recipe_id: str) -> bool:
        return recipe_id in self.discovered

    def discover(self, recipe_id: str) -> bool:
        """Registra a descoberta; devolve True se for nova."""
        is_new = recipe_id not in self.discovered
        self.discovered.add(recipe_id)
        return is_new


# ----------------------------------------------------------------------
# Dados de receitas, alvos e misturas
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
    effect: dict = field(default_factory=dict)
    goal: str = ""
    hint: str = ""
    sound_radius: float = 0.0
    sound_source: str = "reacao"   # origem do som (define o efeito sonoro/visual)
    minigame: str = ""             # síntese que passa por um minigame antes de acontecer (ex.: "decapagem")

    @classmethod
    def from_dict(cls, data: dict) -> "Recipe":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

    @property
    def is_application(self) -> bool:
        return self.type == APPLICATION

    @property
    def components(self) -> frozenset:
        """Tudo o que precisa estar na mistura (reagentes + utensílios)."""
        return frozenset(self.reagents) | frozenset(self.tools)

    def matches(self, chosen: frozenset) -> bool:
        """A mistura bate com a receita. Utensílios não são consumidos: basta tê-los
        na mochila, então a mistura pode ou não incluí-los."""
        return chosen == self.components or (bool(self.tools) and chosen == frozenset(self.reagents))

    @property
    def pretty_equation(self) -> str:
        return pretty_formula(self.equation)


@dataclass
class TargetInfo:
    kind: str
    name: str
    formula: str
    properties: list
    puzzle: str
    unit: str = ""
    wrong: dict = field(default_factory=dict)
    default_wrong: str = "{name} não teve efeito."
    analysis_only: bool = False
    advice: str = ""

    @classmethod
    def from_dict(cls, kind: str, data: dict) -> "TargetInfo":
        return cls(kind=kind, **{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass
class Mixture:
    reagents: frozenset
    message: str
    equation: str = ""
    damage: float = 0.0
    sound: float = 0.0
    keep: bool = False   # reação fraca/inútil que não gasta nada (só ensina)


@dataclass
class Outcome:
    """Resultado de uma tentativa (aplicar reagente ou misturar na bancada)."""
    success: bool
    message: str
    equation: str = ""
    completed: bool = False
    recipe: Recipe = None
    discovered: bool = False
    wasted: bool = False   # gastou reagente sem resultado útil (zera a eficiência)


@dataclass
class ReactionCheck:
    ok: bool
    reason: str
    missing: dict


# ----------------------------------------------------------------------
# Motor
# ----------------------------------------------------------------------
class ChemistryEngine:
    def __init__(self, items: ItemDatabase = None, recipes_path=config.RECIPES_FILE):
        self.items = items or ItemDatabase()
        data = _load_json(recipes_path)
        self.recipes = [Recipe.from_dict(d) for d in data["recipes"]]
        self.targets = {kind: TargetInfo.from_dict(kind, d) for kind, d in data["targets"].items()}
        self.mixtures = [
            Mixture(frozenset(m["reagents"]), m["message"], m.get("equation", ""), m.get("damage", 0.0),
                    m.get("sound", 0.0), m.get("keep", False))
            for m in data.get("mixtures", [])
        ]
        self._validate()

    def _validate(self) -> None:
        def check_item(item_id, where):
            if item_id not in self.items.items:
                raise ValueError(f"{where}: item desconhecido '{item_id}'")

        ids = set()
        for recipe in self.recipes:
            where = f"recipes.json (receita '{recipe.id}')"
            if recipe.id in ids:
                raise ValueError(f"{where}: id repetido")
            ids.add(recipe.id)
            if recipe.type not in (SYNTHESIS, APPLICATION):
                raise ValueError(f"{where}: type deve ser '{SYNTHESIS}' ou '{APPLICATION}'")
            for item_id in list(recipe.reagents) + list(recipe.tools):
                check_item(item_id, where)
            for tool in recipe.tools:
                if not self.items.is_tool(tool):
                    raise ValueError(f"{where}: '{tool}' não é utensílio")
            if recipe.is_application:
                if recipe.target not in self.targets:
                    raise ValueError(f"{where}: alvo desconhecido '{recipe.target}'")
                if len(recipe.reagents) != 1:
                    raise ValueError(f"{where}: aplicação deve usar exatamente um reagente")
            else:
                if not recipe.effect or not set(recipe.effect) <= VALID_EFFECTS:
                    raise ValueError(f"{where}: efeito inválido {recipe.effect}")
                for item_id in recipe.effect.get("item", {}):
                    check_item(item_id, where)
                if not recipe.goal or not recipe.hint:
                    raise ValueError(f"{where}: síntese precisa de 'goal' e 'hint' (caderno)")
        for kind, info in self.targets.items():
            where = f"recipes.json (alvo '{kind}')"
            if BLANK not in info.puzzle:
                raise ValueError(f"{where}: a equação 'puzzle' precisa de uma lacuna {BLANK}")
            for item_id in info.wrong:
                check_item(item_id, where)
        for mixture in self.mixtures:
            for item_id in mixture.reagents:
                check_item(item_id, "recipes.json (misturas)")

    # ------------------------------------------------------------------
    # Consultas
    # ------------------------------------------------------------------
    def recipe(self, recipe_id: str) -> Recipe:
        return next(r for r in self.recipes if r.id == recipe_id)

    @property
    def synthesis_recipes(self):
        return [r for r in self.recipes if not r.is_application]

    def recipes_for_target(self, target_kind: str):
        return [r for r in self.recipes if r.is_application and r.target == target_kind]

    def target_info(self, target_kind: str) -> TargetInfo:
        return self.targets[target_kind]

    def _application_recipe(self, target_kind: str, item_id: str):
        return next((r for r in self.recipes_for_target(target_kind) if item_id in r.reagents), None)

    def _formula_list(self, item_ids) -> str:
        return " + ".join(self.items.formula(i) for i in item_ids)

    # ------------------------------------------------------------------
    # Obstáculos: aplicar um reagente escolhido pelo jogador
    # ------------------------------------------------------------------
    def apply_reagent(self, target, item_id: str, player, inventory: Inventory, acoustics, notebook: Notebook) -> Outcome:
        formula = self.items.formula(item_id)
        if inventory.count(item_id) == 0:
            return Outcome(False, f"Sem {formula} no inventário.")
        info = self.target_info(target.kind)
        recipe = self._application_recipe(target.kind, item_id)

        if recipe is None:
            return self._wrong_application(info, item_id, player, inventory, acoustics, target)

        # Estequiometria: usa o necessário para os mols restantes, ou tudo o que houver.
        per_mol = recipe.reagents[item_id]
        needed = math.ceil(per_mol * target.amount - 1e-9)
        used = min(inventory.count(item_id), needed)
        inventory.remove(item_id, used)
        mols = min(target.amount, used / per_mol)
        target.consume(mols, recipe)
        discovered = notebook.discover(recipe.id)
        if recipe.sound_radius > 0:
            acoustics.emit(target.pos, recipe.sound_radius, recipe.sound_source)

        if target.reactive:
            remaining = math.ceil(per_mol * target.amount - 1e-9)
            message = (f"Reação parcial: {used}x {formula} consumiu {format_mol(mols)} mol. "
                       f"Restam {format_mol(target.amount)} mol (faltam {remaining}x {formula}).")
        else:
            message = f"{recipe.name}! ({used}x {formula})"
        return Outcome(True, message, recipe.pretty_equation, not target.reactive, recipe, discovered)

    def _wrong_application(self, info: TargetInfo, item_id, player, inventory, acoustics, target) -> Outcome:
        wrong = info.wrong.get(item_id)
        if self.items.keep_on_wrong(item_id):
            # Item precioso: o jogador percebe o erro antes de gastá-lo.
            text = wrong["message"] if wrong else info.default_wrong.format(name=self.items.name(item_id))
            return Outcome(False, pretty_formula(f"{text} (você guardou o item)"))
        inventory.remove(item_id, 1)  # o erro custa uma dose
        if wrong is None:
            return Outcome(False, pretty_formula(info.default_wrong.format(name=self.items.name(item_id))), wasted=True)
        if wrong.get("damage"):
            player.take_damage(wrong["damage"], DamageType.CHEMICAL)
        if wrong.get("sound"):
            acoustics.emit(target.pos, wrong["sound"], "reacao")
        return Outcome(False, pretty_formula(wrong["message"]), pretty_formula(wrong.get("equation", "")), wasted=True)

    # ------------------------------------------------------------------
    # Bancada: mistura livre
    # ------------------------------------------------------------------
    def check_synthesis(self, recipe: Recipe, player, inventory: Inventory) -> ReactionCheck:
        missing = inventory.missing(recipe.reagents)
        missing_tools = inventory.missing({tool: 1 for tool in recipe.tools})
        if missing_tools and not missing:
            names = ", ".join(self.items.name(t) for t in missing_tools)
            return ReactionCheck(False, f"A reação precisa de um utensílio que você não tem: {names}", missing_tools)
        missing.update(missing_tools)
        if missing:
            listed = ", ".join(f"{qty}x {self.items.formula(i)}" for i, qty in missing.items())
            return ReactionCheck(False, f"Proporção insuficiente: faltam {listed}", missing)
        if recipe.effect.get("heal") and player.life >= player.max_life:
            return ReactionCheck(False, "Vida já está cheia — guarde os reagentes", missing)
        if recipe.effect.get("armor") and player.armor >= player.max_armor:
            return ReactionCheck(False, "Armadura já está completa", missing)
        return ReactionCheck(True, "Pronto", missing)

    def mix(self, selection, player, inventory: Inventory, acoustics, notebook: Notebook) -> Outcome:
        chosen = frozenset(selection)
        if not chosen:
            return Outcome(False, "Marque os reagentes da mistura (1-9) e aperte Enter.")
        if any(inventory.count(i) == 0 for i in chosen):
            return Outcome(False, "A mistura tem itens que você não possui mais.")

        recipe = self.find_synthesis(chosen)
        if recipe is not None:
            check = self.check_synthesis(recipe, player, inventory)
            if not check.ok:
                return Outcome(False, check.reason)
            return self.perform_synthesis(recipe, player, inventory, acoustics, notebook)

        for mixture in self.mixtures:
            if mixture.reagents == chosen:
                if mixture.keep:
                    return Outcome(False, pretty_formula(mixture.message), pretty_formula(mixture.equation))
                for item_id in chosen:
                    inventory.remove(item_id, 1)
                if mixture.damage:
                    player.take_damage(mixture.damage, DamageType.CHEMICAL)
                if mixture.sound:
                    acoustics.emit(player.pos, mixture.sound, "reacao")
                return Outcome(False, pretty_formula(mixture.message), pretty_formula(mixture.equation), wasted=True)

        # Sem reação: dicas sem gastar nada.
        for recipe in self.synthesis_recipes:
            if chosen < recipe.components:
                return Outcome(False, "Algo começou a reagir, mas parece faltar um componente.")
            if recipe.components < chosen:
                return Outcome(False, "Há itens sobrando na mistura: eles atrapalham a reação.")
        return Outcome(False, f"Nada útil aconteceu: {self._formula_list(sorted(chosen))} não reagem entre si.")

    def find_synthesis(self, selection):
        """Receita de síntese que bate com a mistura (ou None)."""
        chosen = frozenset(selection)
        return next((r for r in self.synthesis_recipes if r.matches(chosen)), None)

    def perform_synthesis(self, recipe: Recipe, player, inventory, acoustics, notebook) -> Outcome:
        for item_id, qty in recipe.reagents.items():
            inventory.remove(item_id, qty)
        effects = []
        if recipe.effect.get("heal"):
            player.heal(recipe.effect["heal"])
            effects.append(f"+{recipe.effect['heal']} coração")
        if recipe.effect.get("armor"):
            player.add_armor(recipe.effect["armor"])
            effects.append(f"+{recipe.effect['armor']} placa de armadura")
        if recipe.effect.get("gas_filter"):
            player.equip_gas_filter(recipe.effect["gas_filter"])
            effects.append(f"filtro de gás por {recipe.effect['gas_filter']} s")
        for item_id, qty in recipe.effect.get("item", {}).items():
            inventory.add(item_id, qty)
            effects.append(f"+{qty} {self.items.name(item_id)}")
        if recipe.sound_radius > 0:
            acoustics.emit(player.pos, recipe.sound_radius, recipe.sound_source)
        discovered = notebook.discover(recipe.id)
        prefix = "Nova reação descoberta! " if discovered else ""
        return Outcome(True, f"{prefix}{recipe.name}: {', '.join(effects)}", recipe.pretty_equation,
                       True, recipe, discovered)
