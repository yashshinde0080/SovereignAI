"use client"

import * as React from "react"
import { Tabs as TabsPrimitive } from "radix-ui"
import { motion } from "framer-motion"

import { cn } from "@/lib/utils"
import { useReducedMotion } from "@/hooks/useReducedMotion"

type TabsCtx = { id: string; value: string }
const TabsContext = React.createContext<TabsCtx>({ id: "tabs", value: "" })

function Tabs({
  className,
  value,
  defaultValue,
  onValueChange,
  ...props
}: React.ComponentProps<typeof TabsPrimitive.Root>) {
  const id = React.useId()
  const [internal, setInternal] = React.useState(defaultValue ?? "")
  const current = value ?? internal
  const isControlled = value !== undefined
  return (
    <TabsContext.Provider value={{ id, value: current }}>
      <TabsPrimitive.Root
        data-slot="tabs"
        value={isControlled ? value : current}
        defaultValue={defaultValue}
        onValueChange={(v) => { if (!isControlled) setInternal(v); onValueChange?.(v) }}
        className={cn("flex flex-col gap-2", className)}
        {...props}
      />
    </TabsContext.Provider>
  )
}

function TabsList({
  className,
  ...props
}: React.ComponentProps<typeof TabsPrimitive.List>) {
  return (
    <TabsPrimitive.List
      data-slot="tabs-list"
      className={cn(
        "bg-muted text-muted-foreground relative inline-flex h-9 w-fit items-center justify-center rounded-lg p-[3px]",
        className
      )}
      {...props}
    />
  )
}

function TabsTrigger({
  className,
  value,
  children,
  ...props
}: React.ComponentProps<typeof TabsPrimitive.Trigger>) {
  const ctx = React.useContext(TabsContext)
  const reduce = useReducedMotion()
  const active = ctx.value === value
  return (
    <TabsPrimitive.Trigger
      data-slot="tabs-trigger"
      value={value}
      className={cn(
        "relative focus-visible:border-ring focus-visible:ring-ring/50 focus-visible:outline-ring dark:text-muted-foreground inline-flex h-[calc(100%-1px)] flex-1 items-center justify-center gap-1.5 rounded-md border border-transparent px-2 py-1 text-sm font-medium whitespace-nowrap transition-colors focus-visible:ring-[3px] focus-visible:outline-1 disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
        active ? "text-foreground dark:text-foreground" : "text-muted-foreground hover:text-foreground",
        className
      )}
      {...props}
    >
      {active && (
        reduce ? (
          <span className="absolute inset-0 rounded-md bg-background shadow-sm border border-transparent" />
        ) : (
          <motion.span
            layoutId={`tab-indicator-${ctx.id}`}
            className="absolute inset-0 rounded-md bg-background shadow-sm border border-transparent"
            transition={{ type: "spring", stiffness: 500, damping: 38 }}
          />
        )
      )}
      <span className="relative z-[1] inline-flex items-center gap-1.5">{children}</span>
    </TabsPrimitive.Trigger>
  )
}

function TabsContent({
  className,
  ...props
}: React.ComponentProps<typeof TabsPrimitive.Content>) {
  return (
    <TabsPrimitive.Content
      data-slot="tabs-content"
      className={cn("flex-1 outline-none data-[state=active]:animate-in data-[state=active]:fade-in-0 data-[state=active]:slide-in-from-bottom-1 data-[state=active]:duration-200 motion-reduce:animate-none", className)}
      {...props}
    />
  )
}

export { Tabs, TabsList, TabsTrigger, TabsContent }