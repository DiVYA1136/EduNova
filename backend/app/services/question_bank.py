"""Curated offline question bank used by the AI fallback generator (and the demo seed).

Each entry: (text, [4 options], correct_index, explanation, difficulty).
Keys are keyword groups matched against the requested topic.
"""

BANK: dict[tuple[str, ...], list[tuple[str, list[str], int, str, str]]] = {
    ("oop", "object", "class", "inheritance", "polymorphism", "encapsulation", "abstraction"): [
        ("Which OOP principle lets a subclass reuse the fields and methods of its parent class?",
         ["Inheritance", "Encapsulation", "Polymorphism", "Abstraction"], 0,
         "Inheritance lets a child class acquire members of a parent class.", "EASY"),
        ("Which principle is achieved by making fields private and exposing getters/setters?",
         ["Polymorphism", "Encapsulation", "Inheritance", "Composition"], 1,
         "Encapsulation hides internal state behind a controlled interface.", "EASY"),
        ("A method in a subclass with the same signature as in its superclass is an example of:",
         ["Method overloading", "Method hiding of fields", "Method overriding", "Constructor chaining"], 2,
         "Overriding replaces the inherited implementation; it is runtime polymorphism.", "MEDIUM"),
        ("Which statement about abstract classes in Java is true?",
         ["They can be instantiated directly", "They cannot have constructors",
          "They may contain both abstract and concrete methods", "All their methods must be static"], 2,
         "Abstract classes can mix abstract and implemented methods but cannot be instantiated.", "MEDIUM"),
        ("Calling an overridden method through a superclass reference executes which version?",
         ["The superclass version always", "The version of the object's runtime class",
          "The version chosen at compile time by the reference type", "Neither; it is a compile error"], 1,
         "Dynamic dispatch selects the implementation based on the actual object type.", "HARD"),
        ("Which relationship best describes 'a Car has an Engine'?",
         ["Inheritance (is-a)", "Composition (has-a)", "Polymorphism", "Interface implementation"], 1,
         "Has-a relationships are modelled with composition/aggregation.", "EASY"),
        ("Two methods named add(int, int) and add(double, double) in one class demonstrate:",
         ["Overriding", "Overloading", "Encapsulation", "Inheritance"], 1,
         "Same name, different parameter lists in one class is overloading (compile-time polymorphism).", "MEDIUM"),
    ],
    ("sql", "database", "join", "normaliz", "query", "queries", "dbms", "relational"): [
        ("Which SQL clause filters groups after aggregation?",
         ["WHERE", "HAVING", "ORDER BY", "LIMIT"], 1, "HAVING filters aggregated groups; WHERE filters rows.", "EASY"),
        ("An INNER JOIN returns:",
         ["All rows from the left table", "Only rows with matching keys in both tables",
          "All rows from both tables", "Rows without matches"], 1,
         "INNER JOIN keeps only rows that satisfy the join condition in both tables.", "EASY"),
        ("A table in 2NF must also be in 1NF and have no:",
         ["Primary key", "Partial dependency on a composite key", "Foreign keys", "Indexes"], 1,
         "2NF removes partial dependencies of non-key attributes on part of a composite key.", "MEDIUM"),
        ("Which constraint guarantees that a column value exists in another table?",
         ["UNIQUE", "CHECK", "FOREIGN KEY", "NOT NULL"], 2,
         "A foreign key enforces referential integrity to the referenced table.", "EASY"),
        ("Which isolation problem is prevented by SELECT ... FOR UPDATE in a transaction?",
         ["Lost updates from concurrent writers", "Syntax errors", "Slow indexes", "Disk fragmentation"], 0,
         "Row locks serialise concurrent writers so one update cannot overwrite another unseen.", "HARD"),
        ("A LEFT JOIN with no matching right row produces what for the right table's columns?",
         ["Zero", "Empty string", "NULL", "The row is dropped"], 2,
         "Unmatched right-side columns are NULL in a LEFT JOIN.", "MEDIUM"),
    ],
    ("array", "list", "stack", "queue", "tree", "graph", "data structure", "hash"): [
        ("Which data structure follows Last-In, First-Out order?",
         ["Queue", "Stack", "Linked list", "Heap"], 1, "A stack removes the most recently added item first.", "EASY"),
        ("Average time complexity of lookup in a well-distributed hash table is:",
         ["O(1)", "O(log n)", "O(n)", "O(n log n)"], 0, "Hashing gives constant average-time access.", "MEDIUM"),
        ("Which traversal of a binary search tree yields keys in sorted order?",
         ["Pre-order", "Post-order", "In-order", "Level-order"], 2,
         "In-order visits left subtree, node, right subtree, producing ascending keys.", "MEDIUM"),
        ("Accessing the i-th element of an array is:",
         ["O(1)", "O(log n)", "O(n)", "O(i²)"], 0, "Arrays support direct index arithmetic.", "EASY"),
        ("Which structure is best suited for breadth-first search?",
         ["Stack", "Queue", "Binary heap", "Hash set"], 1, "BFS processes vertices in FIFO order using a queue.", "MEDIUM"),
    ],
    ("algorithm", "sort", "search", "complexity", "big o", "recursion", "recursive"): [
        ("Binary search requires the input to be:",
         ["Sorted", "Unique", "A linked list", "Of even length"], 0, "Binary search halves a sorted range.", "EASY"),
        ("What is the worst-case time complexity of quicksort?",
         ["O(n)", "O(n log n)", "O(n²)", "O(log n)"], 2,
         "Poor pivots (e.g. already-sorted input) degrade quicksort to O(n²).", "MEDIUM"),
        ("Every correct recursive function must have:",
         ["A loop", "A base case", "Two recursive calls", "A global variable"], 1,
         "The base case stops the recursion.", "EASY"),
        ("Merge sort's time complexity in all cases is:",
         ["O(n)", "O(n log n)", "O(n²)", "O(2ⁿ)"], 1, "It always splits in half and merges in linear time.", "MEDIUM"),
        ("Naive recursive Fibonacci has which time complexity?",
         ["O(n)", "O(n log n)", "O(2ⁿ)", "O(1)"], 2, "Each call branches twice, recomputing subproblems.", "HARD"),
    ],
    ("python",): [
        ("Which Python type is immutable?", ["list", "dict", "tuple", "set"], 2,
         "Tuples cannot be modified after creation.", "EASY"),
        ("What does `len({1, 1, 2})` return?", ["3", "2", "1", "Error"], 1,
         "Sets drop duplicates, leaving {1, 2}.", "EASY"),
        ("Which keyword defines a generator function?", ["return", "yield", "async", "lambda"], 1,
         "A function containing yield returns a generator.", "MEDIUM"),
        ("What is the output of `[x*2 for x in range(3)]`?", ["[0, 2, 4]", "[2, 4, 6]", "[0, 1, 2]", "[1, 2, 3]"], 0,
         "range(3) yields 0, 1, 2; each doubled.", "EASY"),
    ],
    ("java", "jvm", "exception"): [
        ("Which component executes Java bytecode?", ["JDK compiler", "JVM", "javadoc", "JAR tool"], 1,
         "The Java Virtual Machine interprets/JIT-compiles bytecode.", "EASY"),
        ("Which exception type must be declared or caught?", ["RuntimeException", "Error",
                                                             "Checked exception", "NullPointerException"], 2,
         "Checked exceptions are enforced by the compiler.", "MEDIUM"),
        ("String objects in Java are:", ["Mutable", "Immutable", "Primitive", "Always null by default in locals"], 1,
         "String is immutable; use StringBuilder for mutation.", "EASY"),
        ("Which keyword prevents a class from being subclassed?", ["static", "final", "private", "sealed only"], 1,
         "A final class cannot be extended.", "MEDIUM"),
    ],
    ("html", "css", "javascript", "react", "web", "frontend"): [
        ("Which HTTP method is idempotent and used to replace a resource?", ["POST", "PUT", "PATCH", "CONNECT"], 1,
         "PUT replaces a resource; repeating it has the same effect.", "MEDIUM"),
        ("In React, state updates should be done with:", ["Direct mutation", "The setter from useState",
                                                         "document.getElementById", "A global variable"], 1,
         "Calling the state setter schedules a re-render.", "EASY"),
        ("Which CSS property creates a flex container?", ["display: flex", "position: flex", "float: flex",
                                                          "flex: container"], 0,
         "display: flex turns an element into a flex container.", "EASY"),
        ("`===` in JavaScript compares:", ["Value only with coercion", "Value and type without coercion",
                                           "References only", "Length only"], 1,
         "Strict equality does not coerce types.", "EASY"),
    ],
}


def generic_templates(topic: str, course_title: str, material_titles: list[str]):
    """Topic-agnostic questions that are always correct. Instructors are told to refine them."""
    src = material_titles[0] if material_titles else f"the {course_title} course notes"
    return [
        (f"When revising '{topic}', which activity best checks real understanding?",
         ["Explaining the concept in your own words and solving a practice problem", "Re-reading only the headings",
          "Memorising page numbers", "Skipping the worked examples"], 0,
         "Active recall and practice reveal gaps that passive re-reading hides.", "EASY"),
        (f"You scored poorly on '{topic}'. What is the most effective next step?",
         [f"Review '{src}' and attempt another practice assessment", "Wait and hope the next test is easier",
          "Only memorise the previous answers", "Avoid the topic entirely"], 0,
         "Targeted review of material followed by practice closes knowledge gaps.", "EASY"),
        (f"Which resource in {course_title} is the primary reference for '{topic}'?",
         [f"The uploaded course material '{src}'", "An unrelated social media post", "A random forum guess",
          "No resource is needed"], 0, "Course materials are curated by the instructor for this topic.", "EASY"),
        (f"Before attempting an assessment on '{topic}', a student should:",
         ["Study the key definitions and work through examples", "Start the timer and look things up afterwards",
          "Share answers with classmates during the attempt", "Refresh the page to reset the timer"], 0,
         "Preparation beforehand is the only legitimate strategy; the timer cannot be reset.", "EASY"),
    ]


def match_bank(topic: str):
    from app.utils.helpers import keyword_match

    out = []
    for keys, items in BANK.items():
        if any(keyword_match(topic, k) for k in keys):
            out.extend(items)
    return out
