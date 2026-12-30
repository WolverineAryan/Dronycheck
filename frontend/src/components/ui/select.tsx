"use client";

import * as React from "react";
import { Check, ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

export interface SelectProps
  extends React.SelectHTMLAttributes<HTMLSelectElement> {}

interface ParsedOption {
  value: string;
  label: string;
  disabled: boolean;
}

function nodeToText(node: React.ReactNode): string {
  if (node === null || node === undefined || typeof node === "boolean") {
    return "";
  }
  if (typeof node === "string" || typeof node === "number") {
    return String(node);
  }
  if (Array.isArray(node)) {
    return node.map(nodeToText).join("");
  }
  if (React.isValidElement<{ children?: React.ReactNode }>(node)) {
    return nodeToText(node.props.children);
  }
  return "";
}

function extractOptions(children: React.ReactNode): ParsedOption[] {
  const result: ParsedOption[] = [];
  React.Children.forEach(children, (child) => {
    if (!React.isValidElement(child)) return;
    if (child.type === React.Fragment) {
      const fragProps = child.props as { children?: React.ReactNode };
      result.push(...extractOptions(fragProps.children));
      return;
    }
    if (child.type === "option") {
      const optProps = child.props as React.OptionHTMLAttributes<HTMLOptionElement>;
      const label = nodeToText(optProps.children);
      const val =
        optProps.value !== undefined ? String(optProps.value) : label;
      result.push({
        value: val,
        label: label || val,
        disabled: Boolean(optProps.disabled),
      });
    }
  });
  return result;
}

const Select = React.forwardRef<HTMLButtonElement, SelectProps>(
  (
    {
      className,
      children,
      value,
      defaultValue,
      onChange,
      disabled,
      name,
      id,
      title,
      style,
      "aria-label": ariaLabel,
    },
    ref
  ) => {
    const options = React.useMemo(() => extractOptions(children), [children]);
    const isControlled = value !== undefined;
    const [internalValue, setInternalValue] = React.useState<string>(() => {
      if (defaultValue !== undefined) return String(defaultValue);
      return options[0]?.value ?? "";
    });
    const currentValue = isControlled ? String(value ?? "") : internalValue;
    const [open, setOpen] = React.useState(false);
    const [alignRight, setAlignRight] = React.useState(false);
    const [highlighted, setHighlighted] = React.useState(0);
    const wrapperRef = React.useRef<HTMLDivElement>(null);
    const listId = React.useId();

    const selectedIndex = React.useMemo(
      () => options.findIndex((o) => o.value === currentValue),
      [options, currentValue]
    );
    const selectedOption =
      selectedIndex >= 0 ? options[selectedIndex] : options[0];

    React.useEffect(() => {
      if (!open) return;
      setHighlighted(selectedIndex >= 0 ? selectedIndex : 0);
      const el = wrapperRef.current;
      if (el) {
        const rect = el.getBoundingClientRect();
        setAlignRight(window.innerWidth - rect.left < 240);
      }
      const handleOutside = (ev: MouseEvent) => {
        if (wrapperRef.current && !wrapperRef.current.contains(ev.target as Node)) {
          setOpen(false);
        }
      };
      document.addEventListener("mousedown", handleOutside);
      return () => document.removeEventListener("mousedown", handleOutside);
    }, [open, selectedIndex]);

    const commitValue = (nextVal: string) => {
      if (!isControlled) {
        setInternalValue(nextVal);
      }
      if (onChange) {
        const synthetic = {
          target: { value: nextVal, name: name ?? "" },
          currentTarget: { value: nextVal, name: name ?? "" },
          preventDefault: () => {},
          stopPropagation: () => {},
        } as unknown as React.ChangeEvent<HTMLSelectElement>;
        onChange(synthetic);
      }
      setOpen(false);
    };

    const handleKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>) => {
      if (disabled) return;
      if (e.key === "Escape") {
        setOpen(false);
        return;
      }
      if (e.key === "ArrowDown") {
        e.preventDefault();
        if (!open) {
          setOpen(true);
        } else if (options.length > 0) {
          setHighlighted((prev) => (prev + 1) % options.length);
        }
        return;
      }
      if (e.key === "ArrowUp") {
        e.preventDefault();
        if (!open) {
          setOpen(true);
        } else if (options.length > 0) {
          setHighlighted((prev) => (prev - 1 + options.length) % options.length);
        }
        return;
      }
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        if (!open) {
          setOpen(true);
        } else {
          const opt = options[highlighted];
          if (opt && !opt.disabled) {
            commitValue(opt.value);
          }
        }
      }
    };

    return (
      <div ref={wrapperRef} className="relative inline-flex w-full items-center">
        <button
          ref={ref}
          id={id}
          type="button"
          title={title}
          style={style}
          disabled={disabled}
          aria-label={ariaLabel}
          aria-haspopup="listbox"
          aria-expanded={open}
          aria-controls={open ? listId : undefined}
          onClick={() => !disabled && setOpen((prev) => !prev)}
          onKeyDown={handleKeyDown}
          className={cn(
            "neu-inset flex h-10 w-full items-center justify-between gap-2 rounded-xl px-3.5 text-left text-sm text-[var(--ink)] whitespace-nowrap transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 disabled:cursor-not-allowed disabled:opacity-50",
            className
          )}
        >
          <span className="truncate">{selectedOption?.label ?? ""}</span>
          <ChevronDown
            className={cn(
              "h-4 w-4 shrink-0 text-[var(--muted)] transition-transform duration-150",
              open && "rotate-180 text-[var(--accent)]"
            )}
          />
        </button>

        {open && options.length > 0 && (
          <ul
            id={listId}
            role="listbox"
            className={cn(
              "neu-raised absolute top-[calc(100%+6px)] z-50 max-h-64 min-w-full w-max max-w-[320px] overflow-y-auto rounded-xl p-1.5",
              alignRight ? "right-0" : "left-0"
            )}
          >
            {options.map((opt, idx) => {
              const isSelected = opt.value === currentValue;
              const isHighlighted = idx === highlighted;
              return (
                <li
                  key={`${opt.value}-${idx}`}
                  role="option"
                  aria-selected={isSelected}
                  onMouseEnter={() => setHighlighted(idx)}
                  onClick={() => {
                    if (!opt.disabled) commitValue(opt.value);
                  }}
                  className={cn(
                    "flex cursor-pointer items-center justify-between gap-3 rounded-lg px-3 py-2 text-xs transition-colors",
                    opt.disabled && "cursor-not-allowed opacity-45",
                    isSelected
                      ? "bg-[var(--accent-soft)] font-semibold text-[var(--accent)]"
                      : isHighlighted
                        ? "bg-[var(--surface-inset)] text-[var(--ink)]"
                        : "text-[var(--ink-secondary)] hover:bg-[var(--surface-inset)] hover:text-[var(--ink)]"
                  )}
                >
                  <span className="truncate">{opt.label}</span>
                  {isSelected && (
                    <Check className="h-3.5 w-3.5 shrink-0 text-[var(--accent)]" />
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    );
  }
);
Select.displayName = "Select";

export { Select };
