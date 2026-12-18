// Fails on a hex colour such as #fff or #1F3D2E in code. Use theme tokens instead.
const HEX = /#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{4}|[0-9a-fA-F]{3})\b/;

const rule = {
  meta: {
    type: "problem",
    schema: [],
    messages: { hex: "Hex colour found. Use a theme token (for example bg-forest) instead." },
  },
  create(context) {
    const check = (node, text) => {
      if (HEX.test(text)) context.report({ node, messageId: "hex" });
    };
    return {
      Literal(node) {
        if (typeof node.value === "string") check(node, node.value);
      },
      TemplateElement(node) {
        check(node, node.value.raw);
      },
    };
  },
};

export default rule;
