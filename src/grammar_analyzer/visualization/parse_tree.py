
from html import escape


# ============================================================
# HELPER FUNCTION: DISPLAY HTML
# ============================================================

def _show_html(html_content):

    try:
        from IPython.display import display, HTML
        display(HTML(html_content))

    except ImportError:
        print(html_content)


# ============================================================
# TRADITIONAL PARSE TREE
# Used by top-down parsing algorithms.
# ============================================================

def render_parse_tree(tree, title="Traditional Parse Tree"):

    if tree is None:
        return None

    horizontal_gap = 30
    vertical_gap = 100
    node_height = 42
    side_padding = 35

    def get_node_width(node):
        symbol = str(node.get("symbol", ""))
        return max(65, len(symbol) * 11 + 24)

    def calculate_width(node):

        children = node.get("children", [])

        if not children:
            return get_node_width(node)

        children_width = (
            sum(calculate_width(child) for child in children)
            + horizontal_gap * (len(children) - 1)
        )

        return max(get_node_width(node), children_width)

    positions = []
    edges = []

    def arrange(node, left, depth):

        children = node.get("children", [])
        width = calculate_width(node)

        center_x = left + width / 2
        center_y = 40 + depth * vertical_gap

        positions.append({
            "x": center_x,
            "y": center_y,
            "symbol": node.get("symbol", "")
        })

        if children:

            children_width = (
                sum(calculate_width(child) for child in children)
                + horizontal_gap * (len(children) - 1)
            )

            child_left = left + (width - children_width) / 2

            for child in children:

                child_width = calculate_width(child)

                child_x = child_left + child_width / 2
                child_y = center_y + vertical_gap

                edges.append(
                    (center_x, center_y, child_x, child_y)
                )

                arrange(child, child_left, depth + 1)

                child_left += child_width + horizontal_gap

    total_tree_width = calculate_width(tree)

    arrange(tree, side_padding, 0)

    total_width = total_tree_width + 2 * side_padding

    max_depth = max(item["y"] for item in positions)
    total_height = max_depth + node_height + 30

    lines = ""

    for x1, y1, x2, y2 in edges:

        lines += f"""
        <line x1="{x1}" y1="{y1 + node_height / 2}"
              x2="{x2}" y2="{y2 - node_height / 2}"
              stroke="#475569"
              stroke-width="2"/>
        """

    nodes = ""

    for item in positions:

        x = item["x"]
        y = item["y"]

        symbol_text = str(item["symbol"])
        symbol = escape(symbol_text)
        width = max(65, len(symbol_text) * 11 + 24)

        nodes += f"""
        <rect x="{x - width / 2}"
              y="{y - node_height / 2}"
              width="{width}"
              height="{node_height}"
              rx="8"
              fill="#ffffff"
              stroke="#2563eb"
              stroke-width="2"/>

        <text x="{x}" y="{y + 5}"
              text-anchor="middle"
              font-size="14"
              font-weight="bold"
              fill="#172554">{symbol}</text>
        """

    svg = f"""
    <div style="overflow-x:auto;
                background:#ffffff;
                border:1px solid #cbd5e1;
                border-radius:10px;
                padding:20px;">

        <svg width="{total_width}"
             height="{total_height}"
             viewBox="0 0 {total_width} {total_height}"
             xmlns="http://www.w3.org/2000/svg">

            {lines}
            {nodes}

        </svg>
    </div>
    """

    return f"<h3>{escape(str(title))}</h3>" + svg


def display_parse_tree(tree, title="Traditional Parse Tree"):

    if tree is None:
        print("No parse tree available.")
        return

    html_content = render_parse_tree(tree, title)

    _show_html(html_content)


# ============================================================
# BOTTOM-UP PARSE TREE
# Used by LR(0), SLR(1), and Operator Precedence parsers.
# Arrows point from children toward their parent.
# ============================================================

def render_bottom_up_parse_tree(
    tree,
    title="Bottom-Up Parse Tree"
):

    if tree is None:
        return None

    horizontal_gap = 34
    vertical_gap = 105
    node_height = 44
    side_padding = 45

    def get_node_width(node):
        symbol = str(node.get("symbol", ""))
        return max(70, len(symbol) * 12 + 26)

    def calculate_width(node):

        children = node.get("children", [])

        if not children:
            return get_node_width(node)

        children_width = (
            sum(calculate_width(child) for child in children)
            + horizontal_gap * (len(children) - 1)
        )

        return max(get_node_width(node), children_width)

    positions = []
    edges = []

    def arrange(node, left, depth):

        children = node.get("children", [])
        width = calculate_width(node)

        center_x = left + width / 2
        center_y = 45 + depth * vertical_gap

        positions.append({
            "x": center_x,
            "y": center_y,
            "symbol": node.get("symbol", "")
        })

        if children:

            children_width = (
                sum(calculate_width(child) for child in children)
                + horizontal_gap * (len(children) - 1)
            )

            child_left = left + (width - children_width) / 2

            for child in children:

                child_width = calculate_width(child)

                child_x = child_left + child_width / 2
                child_y = center_y + vertical_gap

                # Arrow direction: CHILD -> PARENT

                edges.append((
                    child_x,
                    child_y - node_height / 2,
                    center_x,
                    center_y + node_height / 2
                ))

                arrange(child, child_left, depth + 1)

                child_left += child_width + horizontal_gap

    total_tree_width = calculate_width(tree)

    arrange(tree, side_padding, 0)

    total_width = total_tree_width + 2 * side_padding

    max_depth = max(item["y"] for item in positions)
    total_height = max_depth + node_height + 45

    lines = ""

    for x1, y1, x2, y2 in edges:

        lines += f"""
        <line x1="{x1}" y1="{y1}"
              x2="{x2}" y2="{y2}"
              stroke="#475569"
              stroke-width="2.2"
              marker-end="url(#bottomUpArrow)"/>
        """

    nodes = ""

    for item in positions:

        x = item["x"]
        y = item["y"]

        symbol_text = str(item["symbol"])
        symbol = escape(symbol_text)

        width = max(70, len(symbol_text) * 12 + 26)

        nodes += f"""
        <rect x="{x - width / 2}"
              y="{y - node_height / 2}"
              width="{width}"
              height="{node_height}"
              rx="9"
              fill="#ffffff"
              stroke="#2563eb"
              stroke-width="2"/>

        <text x="{x}" y="{y + 5}"
              text-anchor="middle"
              font-size="14"
              font-weight="bold"
              fill="#172554">{symbol}</text>
        """

    svg = f"""
    <div style="overflow-x:auto;
                background:#ffffff;
                border:1px solid #cbd5e1;
                border-radius:10px;
                padding:20px;
                margin:10px 0;">

      <svg width="{total_width}"
           height="{total_height}"
           viewBox="0 0 {total_width} {total_height}"
           xmlns="http://www.w3.org/2000/svg">

        <defs>
          <marker id="bottomUpArrow"
                  markerWidth="10"
                  markerHeight="8"
                  refX="8"
                  refY="4"
                  orient="auto"
                  markerUnits="strokeWidth">

            <path d="M0,0 L10,4 L0,8 z"
                  fill="#475569"/>
          </marker>
        </defs>

        {lines}
        {nodes}

      </svg>
    </div>
    """

    description = (
        "<p style='color:#475569;'>"
        "Arrows point upward from children to parent."
        "</p>"
    )

    return (
        f"<h3>{escape(str(title))}</h3>"
        + description
        + svg
    )


def display_bottom_up_parse_tree(
    tree,
    title="Bottom-Up Parse Tree"
):

    if tree is None:
        print("No parse tree available.")
        return

    html_content = render_bottom_up_parse_tree(tree, title)

    _show_html(html_content)
