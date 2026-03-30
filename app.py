import streamlit as st
import plotly.express as px
import pandas as pd
from parse_recipes import (
    get_item_names,
    get_manufacturing_recipes,
    get_crafting_recipes,
    get_cooking_recipes,
    get_recipes_for_blueprint,
    BLUEPRINT_ENERGY_LEVELS,
    BLUEPRINT_POOL_CHANCES,
)

# =========================
# Page configuration
# =========================

st.set_page_config(page_title="DX9 Craft Dashboard", layout="wide")
st.title("DX9 Craft Dashboard")

# =========================
# Load data once
# =========================

@st.cache_data
def load_data():
    return {
        "Manufacturing": get_manufacturing_recipes(),
        "Crafting": get_crafting_recipes(),
        "Cooking": get_cooking_recipes(),
        "item_names": get_item_names(),
    }

data = load_data()

# =========================
# Blueprint configuration
# =========================

BLUEPRINT_TYPES = {
    "Blurry Blueprint (1000)": 1000,
    "Encrypted Blueprint (1001)": 1001,
    "Sealed Blueprint (1002)": 1002,
    "Invocation Blueprint (1003)": 1003,
    "Constellation Blueprint (8909)": 8909,
}

# =========================
# Tabs
# =========================

tab_blueprint, tab_calculator = st.tabs(["Blueprint Drops", "Craft Calculator"])

# =========================
# Tab 1: Blueprint Drops
# =========================

with tab_blueprint:
    st.header("Blueprint Drop Analysis")

    col_sel, col_info = st.columns([1, 2])

    with col_sel:
        bp_name = st.selectbox(
            "Select Blueprint Type:",
            list(BLUEPRINT_TYPES.keys()),
            key="bp_select",
        )
        bp_id = BLUEPRINT_TYPES[bp_name]

    # Get full blueprint analysis from parse_recipes
    bp_data = get_recipes_for_blueprint(bp_id)
    energy_dist = BLUEPRINT_ENERGY_LEVELS[bp_id]

    with col_info:
        energy_str = ", ".join(
            f"E{e} ({p*100:.0f}%)" for e, p in energy_dist
        )
        st.info(f"**{bp_name}**\n\nEnergy levels: {energy_str}")

    # --- Pool selection probabilities ---
    st.subheader("Profession Pool Probabilities")
    pool_cols = st.columns(3)
    for i, (prof, info) in enumerate(BLUEPRINT_POOL_CHANCES.items()):
        with pool_cols[i]:
            st.metric(prof, f"{info['probability'] * 100:.0f}%")

    # --- Energy level probabilities ---
    st.subheader("Energy Level Probabilities")
    energy_df = pd.DataFrame([
        {"Energy Level": e, "Probability": f"{p * 100:.0f}%"}
        for e, p in energy_dist
    ])
    st.dataframe(energy_df, use_container_width=True, hide_index=True)

    # --- Per-profession recipe tables ---
    st.subheader("Possible Recipe Drops")

    for prof_name in ["Manufacturing", "Crafting", "Cooking"]:
        prof_data = bp_data[prof_name]
        pool_prob = prof_data["pool_probability"]

        if not prof_data["energy_levels"]:
            continue

        st.markdown(f"### {prof_name} (pool: {pool_prob * 100:.0f}%)")

        for el in prof_data["energy_levels"]:
            energy = el["energy"]
            energy_prob = el["energy_probability"]
            recipes = el["recipes"]
            n_recipes = len(recipes)

            if n_recipes == 0:
                continue

            label = (
                f"Energy {energy} — "
                f"{energy_prob*100:.0f}% chance — "
                f"{n_recipes} recipes"
            )

            with st.expander(label, expanded=False):
                rows = []
                for r in sorted(recipes, key=lambda x: x["probability"], reverse=True):
                    recipe_prob = r["probability"]
                    combined = pool_prob * energy_prob * recipe_prob * 100
                    rows.append({
                        "Item": r["item_name"],
                        "ID": r["item_id"],
                        "Lv": r["item_lv"],
                        "Rad": r["rad"],
                        "In-bracket %": f"{recipe_prob * 100:.2f}%",
                        "Combined Drop %": f"{combined:.4f}%",
                        "Mat 1": r["mat1_name"],
                        "Mat 2": r["mat2_name"],
                        "Mat 3": r["mat3_name"],
                    })
                st.dataframe(
                    pd.DataFrame(rows),
                    use_container_width=True,
                    hide_index=True,
                )

# =========================
# Tab 2: Craft Calculator
# =========================

with tab_calculator:
    st.header("Craft Calculator")

    # --- Profession selector ---
    profession = st.radio(
        "Choose the crafting profession:",
        ["Manufacturing", "Crafting", "Cooking"],
        horizontal=True,
        key="calc_prof",
    )

    recipes = data[profession]
    if not recipes:
        st.error(f"No recipes found for {profession}.")
        st.stop()

    # --- Recipe selector with search ---
    # Build unique names (some items appear multiple times with different materials)
    recipe_labels = []
    for i, r in enumerate(recipes):
        name = r.get("item_name", f"ID {r.get('item_id', '?')}")
        label = f"[{r['index']}] {name} (Lv{r['item_lv']})"
        recipe_labels.append(label)

    selected_label = st.selectbox(
        "Select a recipe:", recipe_labels, key="calc_recipe"
    )
    selected_idx = recipe_labels.index(selected_label)
    recipe = recipes[selected_idx]

    # --- Recipe details ---
    st.subheader("Recipe Details")
    detail_cols = st.columns(4)
    with detail_cols[0]:
        st.metric("Product", recipe.get("item_name", "Unknown"))
    with detail_cols[1]:
        st.metric("Item ID", recipe.get("item_id", "?"))
    with detail_cols[2]:
        st.metric("Item Level", recipe.get("item_lv", "?"))
    with detail_cols[3]:
        st.metric("Rad Weight", recipe.get("rad", "?"))

    # Materials display
    st.markdown("**Materials:**")
    mat_cols = st.columns(3)
    mat_names = []
    for i in range(1, 4):
        mid = recipe.get(f"mat{i}_id", 0)
        mname = recipe.get(f"mat{i}_name", "None")
        if mid and mid != 0:
            mat_names.append(mname)
            with mat_cols[i - 1]:
                st.info(f"**Mat {i}:** {mname}\n\n(ID: {mid})")
        else:
            mat_names.append(None)

    st.divider()

    # --- Success rate calculation ---
    st.subheader("Success Rate")
    st.caption(
        "Formula: `(min(skill_lv, paper_lv) × 0.03 + tool_lv × 0.05 + (100 - paper_energy × 10) × 0.01) × 100`"
    )

    sr_cols = st.columns(3)
    with sr_cols[0]:
        skill_lv = st.number_input("Skill Level:", min_value=1, step=1, value=1, key="skill_lv")
    with sr_cols[1]:
        tool_lv = st.number_input("Tool Level:", min_value=0, step=1, value=0, key="tool_lv")
    with sr_cols[2]:
        paper_energy = st.number_input(
            "Paper Energy (1-10):", min_value=1, max_value=10, step=1, value=5, key="paper_energy"
        )

    paper_lv = recipe.get("item_lv", 1)
    success_rate = (
        min(skill_lv, paper_lv) * 0.03
        + tool_lv * 0.05
        + (100 - paper_energy * 10) * 0.01
    ) * 100
    success_rate = max(0.0, min(100.0, success_rate))

    st.success(f"Estimated Success Rate: **{success_rate:.2f}%**")

    st.divider()

    # --- Material quantities and costs ---
    st.subheader("Material Costs")

    attempts = st.number_input("Number of attempts:", min_value=1, step=1, value=1, key="attempts")

    values = []
    costs = []
    header_cols = st.columns([2, 1, 1, 1])
    with header_cols[0]:
        st.markdown("**Ingredient**")
    with header_cols[1]:
        st.markdown("**Quantity**")
    with header_cols[2]:
        st.markdown("**Unit Price**")
    with header_cols[3]:
        st.markdown("**Cost**")

    for i, mname in enumerate(mat_names):
        if mname is None:
            continue
        row_cols = st.columns([2, 1, 1, 1])
        with row_cols[0]:
            st.write(mname)
        with row_cols[1]:
            qty = st.number_input(
                "Qty", min_value=0, step=1, value=1,
                key=f"qty_{profession}_{i}", label_visibility="collapsed",
            )
        with row_cols[2]:
            unit_price = st.number_input(
                "Price", min_value=0, step=1, value=0,
                key=f"unit_{profession}_{i}", label_visibility="collapsed",
            )
        cost = qty * unit_price
        with row_cols[3]:
            st.write(f"{cost:,}")
        values.append({"Ingredient": mname, "Quantity": qty, "Unit Price": unit_price, "Cost": cost})
        costs.append(cost)

    total_cost_one = sum(costs)

    st.divider()

    # --- Output estimation ---
    st.subheader("Profit / Loss Estimation")

    if profession == "Manufacturing":
        typical_yield = 2.0
        st.caption("Manufacturing avg yield: ~2 items per success")
    elif profession == "Cooking":
        typical_yield = 3.0
        st.caption("Cooking avg yield: ~3 items per success")
    else:
        typical_yield = 1.0
        st.caption("Crafting yield: 1 item per success")

    expected_yield = typical_yield * (success_rate / 100)
    total_cost = total_cost_one * attempts
    total_yield = expected_yield * attempts

    selling_price = st.number_input(
        "Selling price per item:", min_value=0, step=1, value=0, key="sell_price"
    )
    total_income = selling_price * total_yield
    profit = total_income - total_cost

    res_cols = st.columns(4)
    with res_cols[0]:
        st.metric("Total Invested", f"{total_cost:,.0f}")
    with res_cols[1]:
        st.metric("Expected Output", f"{total_yield:,.2f}")
    with res_cols[2]:
        st.metric("Gross Income", f"{total_income:,.2f}")
    with res_cols[3]:
        st.metric("Profit / Loss", f"{profit:,.2f}")

    if profit < 0:
        st.error(f"Estimated loss: **{profit:,.2f}**")
    elif profit == 0:
        st.warning("Break even.")
    else:
        st.success(f"Estimated profit: **{profit:,.2f}**")

    st.divider()

    # --- Pie chart ---
    st.subheader("Ingredient Cost Breakdown")
    if total_cost_one > 0:
        fig = px.pie(
            names=[v["Ingredient"] for v in values],
            values=[v["Cost"] for v in values],
            title="Cost per Attempt",
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Fill in ingredient prices to see the cost breakdown.")

    # --- Detail table ---
    st.subheader("Ingredients Detail (per attempt)")
    if values:
        st.dataframe(pd.DataFrame(values), use_container_width=True, hide_index=True)
