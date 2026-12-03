import { type Block, type Inline, parseMarkdown } from "./markdown";

/** How deep `strong` / `em` nest on the card; deeper (a long run of markers), the rest is plain text. React's own
 * recursion overflows the stack at a few thousand levels. */
const MAX_EMPHASIS_DEPTH = 8;

/** The text of inline nodes, without their emphasis (no recursion, however deep they nest). */
function plainText(content: Inline[]): string {
  let text = "";
  const stack = [...content].reverse();
  while (stack.length > 0) {
    const node = stack.pop() as Inline;
    if (typeof node === "string") text += node;
    else for (let at = node.children.length - 1; at >= 0; at--) stack.push(node.children[at]);
  }
  return text;
}

function Inlines({ content, depth = 0 }: { content: Inline[]; depth?: number }) {
  if (depth >= MAX_EMPHASIS_DEPTH) return <>{plainText(content)}</>;
  return (
    <>
      {content.map((node, index) =>
        typeof node === "string" ? (
          node
        ) : node.kind === "strong" ? (
          <strong key={index}>
            <Inlines content={node.children} depth={depth + 1} />
          </strong>
        ) : (
          <em key={index}>
            <Inlines content={node.children} depth={depth + 1} />
          </em>
        ),
      )}
    </>
  );
}

function Blocks({ blocks }: { blocks: Block[] }) {
  return (
    <>
      {blocks.map((block, index) => {
        switch (block.kind) {
          case "heading":
            return (
              <h3 key={index} className="hb-card-h3">
                <Inlines content={block.content} />
              </h3>
            );
          case "paragraph":
            return (
              <p key={index}>
                <Inlines content={block.content} />
              </p>
            );
          case "list": {
            const items = block.items.map((item, at) => (
              <li key={at}>
                <Inlines content={item} />
              </li>
            ));
            return block.ordered ? (
              <ol key={index} start={block.start}>
                {items}
              </ol>
            ) : (
              <ul key={index}>{items}</ul>
            );
          }
          case "table":
            return (
              // A table wider than the card scrolls in its own box; the box takes focus so a keyboard scrolls it too.
              <div key={index} className="hb-card-table" tabIndex={0}>
                <table>
                  <thead>
                    <tr>
                      {block.header.map((cell, at) => (
                        <th key={at} scope="col">
                          <Inlines content={cell} />
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {block.rows.map((row, at) => (
                      <tr key={at}>
                        {row.map((cell, column) => (
                          <td key={column}>
                            <Inlines content={cell} />
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          case "quote":
            return (
              <blockquote key={index} className="hb-card-quote">
                <Blocks blocks={block.blocks} />
              </blockquote>
            );
          case "rule":
            return <hr key={index} className="hb-card-rule" />;
        }
      })}
    </>
  );
}

/** The author's text (`text_uk`, markdown) as the card's blocks: every piece of it is React text, never HTML. */
export function CardText({ source }: { source: string }) {
  return (
    <div className="hb-card-text">
      <Blocks blocks={parseMarkdown(source)} />
    </div>
  );
}
