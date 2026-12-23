// SPDX-License-Identifier: GPL-3.0-only
import { app } from "../../scripts/app.js";

// Keep labels visible even when the two text areas contain saved prompts.
app.registerExtension({
    name: "VolcOmniHuman.PromptLabels",
    nodeCreated(node) {
        if (node.comfyClass !== "VolcOmniHuman20") return;
        for (const widget of node.widgets ?? []) {
            if (!["prompt", "negative_prompt"].includes(widget.name)) continue;
            const field = widget.inputEl ?? widget.element;
            if (!(field instanceof HTMLTextAreaElement)) continue;
            const negative = widget.name === "negative_prompt";
            const label = negative ? "负面提示词" : "正面提示词";
            const color = negative ? "#ffb8ad" : "#a6e3cb";
            const banner = '<svg xmlns="http://www.w3.org/2000/svg" width="110" height="20"><text x="7" y="15" fill="' + color + '" font-size="12" font-family="sans-serif" font-weight="bold">' + label + '</text></svg>';
            field.setAttribute("aria-label", label);
            field.style.backgroundImage = 'url("data:image/svg+xml,' + encodeURIComponent(banner) + '")';
            field.style.backgroundRepeat = "no-repeat";
            field.style.backgroundPosition = "left top";
            field.style.padding = "23px 7px 5px";
            field.style.boxSizing = "border-box";
        }
    }
});
