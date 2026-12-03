# Documents

- `Precedent_presentation.pptx`: 9 slides (agent, architecture, MCP, RAG, APIs, features, trust and limits), with
  speaker notes. Diagrams are native, editable PowerPoint shapes.
- `Precedent_technical_architecture.docx`: one-page technical brief with the architecture diagram.

To rebuild after changes (needs `pip install python-pptx python-docx`, kept out of the app's requirements):

```bash
python docs/build/build_ppt.py docs/Precedent_presentation.pptx
python docs/build/arch_diagram.py docs/build/arch.png
python docs/build/build_doc.py docs/Precedent_technical_architecture.docx docs/build/arch.png
```
