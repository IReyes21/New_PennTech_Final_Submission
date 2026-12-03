#lang racket

;; DSL_2  --  PennTech Screening Rules DSL  (functional paradigm)
;;
;; Purpose: let an analyst define stock-screening rules in a small readable
;; language, then screen a list of stocks or ask WHY a stock passed or failed.
;;
;; Functional ideas used:
;;   * compile-condition is a higher-order function: it turns a rule written as
;;     data, like (and (price-under 100) (return-over 10)), into a predicate
;;     (a closure) that can be applied to any stock.
;;   * the environment is an immutable struct; every form returns a NEW one.
;;   * foldl threads the environment through the program; nothing is mutated.
;;
;; Forms:
;;   (data ("AAPL" 255.42 7.42 62.0) ...)  stocks: symbol, price, 30-day return %, RSI
;;   (rule "name" CONDITION)               define a rule
;;   (rules)                               list the defined rule names
;;   (screen "name")                       which stocks pass the rule
;;   (explain "AAPL" "name")               pass/fail for every part of the rule
;;
;; Conditions:
;;   (price-under N) (price-over N) (return-under N) (return-over N)
;;   (rsi-under N)   (rsi-over N)
;;   (and C ...) (or C ...) (not C)
;;
;; Run in DrRacket (press Run) for a demo, or `raco test DSL_2.rkt` for the tests.
;; The web app runs `racket DSL_2.rkt --stdin` and sends the program on stdin.

(struct env (data rules lines))   ; data: list of rows, rules: immutable hash, lines: output (newest first)

(define (price-of row) (second row))
(define (return-of row) (third row))
(define (rsi-of row) (fourth row))

;; condition (data) -> predicate on a row, or #f when the condition is not valid
(define (compile-condition c)
  (match c
    [(list 'price-under (? real? n)) (lambda (row) (< (price-of row) n))]
    [(list 'price-over (? real? n)) (lambda (row) (> (price-of row) n))]
    [(list 'return-under (? real? n)) (lambda (row) (< (return-of row) n))]
    [(list 'return-over (? real? n)) (lambda (row) (> (return-of row) n))]
    [(list 'rsi-under (? real? n)) (lambda (row) (< (rsi-of row) n))]
    [(list 'rsi-over (? real? n)) (lambda (row) (> (rsi-of row) n))]
    [(list 'and parts ...)
     (define predicates (map compile-condition parts))
     (and (pair? predicates)
          (andmap values predicates)
          (lambda (row) (andmap (lambda (p) (p row)) predicates)))]
    [(list 'or parts ...)
     (define predicates (map compile-condition parts))
     (and (pair? predicates)
          (andmap values predicates)
          (lambda (row) (ormap (lambda (p) (p row)) predicates)))]
    [(list 'not part)
     (define predicate (compile-condition part))
     (and predicate (lambda (row) (not (predicate row))))]
    [_ #f]))

;; explain one stock against one condition: a list of indented pass/fail lines
(define (trace c row depth)
  (define padding (make-string (* 2 depth) #\space))
  (define verdict (if ((compile-condition c) row) "pass" "FAIL"))
  (match c
    [(list (or 'and 'or) parts ...)
     (cons (format "~a~a -> ~a" padding (first c) verdict)
           (append-map (lambda (part) (trace part row (+ depth 1))) parts))]
    [(list 'not part)
     (cons (format "~anot -> ~a" padding verdict)
           (trace part row (+ depth 1)))]
    [_ (list (format "~a~s -> ~a" padding c verdict))]))

(define (find-row rows name)
  (findf (lambda (row) (string=? (first row) name)) rows))

(define (emit e line)
  (struct-copy env e [lines (cons line (env-lines e))]))

(define (emit-all e new-lines)
  (foldl (lambda (line acc) (emit acc line)) e new-lines))

(define (evaluate e form)
  (match form
    [(list 'data rows ...)
     (struct-copy env e [data rows])]
    [(list 'rule (? string? name) test)
     (define predicate (compile-condition test))
     (if predicate
         (struct-copy env e [rules (hash-set (env-rules e) name (cons test predicate))])
         (emit e (format "Error: rule ~s has an invalid condition" name)))]
    [(list 'rules)
     (define names (sort (hash-keys (env-rules e)) string<?))
     (emit e (if (null? names)
                 "Rules: none defined"
                 (format "Rules: ~a" (string-join names ", "))))]
    [(list 'screen (? string? name))
     (define rule (hash-ref (env-rules e) name #f))
     (cond [(not rule) (emit e (format "Error: unknown rule ~s" name))]
           [else
            (define hits (filter (cdr rule) (env-data e)))
            (emit e (if (null? hits)
                        (format "~a: no stock matches" name)
                        (format "~a: ~a" name (string-join (map first hits) ", "))))])]
    [(list 'explain (? string? symbol-name) (? string? name))
     (define rule (hash-ref (env-rules e) name #f))
     (define row (find-row (env-data e) (string-upcase symbol-name)))
     (cond [(not rule) (emit e (format "Error: unknown rule ~s" name))]
           [(not row) (emit e (format "Error: ~a is not in the data" (string-upcase symbol-name)))]
           [else
            (define passed? ((cdr rule) row))
            (emit-all e (cons (format "~a vs ~a: ~a" (first row) name (if passed? "PASS" "FAIL"))
                              (trace (car rule) row 0)))])]
    [_ (emit e (format "Error: unknown expression ~s" form))]))

(define (run forms)
  (define final
    (foldl (lambda (form e) (evaluate e form))
           (env '() (hash) '())
           forms))
  (reverse (env-lines final)))

(define demo-program
  '((data ("AAPL" 255.42 7.42 62.0)
          ("AMD" 82.41 14.2 55.0)
          ("SOFI" 18.32 21.7 71.0)
          ("PLTR" 92.15 -3.0 40.0))
    (rule "cheap-momentum" (and (price-under 100) (return-over 10)))
    (rule "oversold" (rsi-under 30))
    (rules)
    (screen "cheap-momentum")
    (screen "oversold")
    (explain "PLTR" "cheap-momentum")))

(module+ test
  (require rackunit)
  (define stocks
    '(data ("AAPL" 255.42 7.42 62.0) ("AMD" 82.41 14.2 55.0)
           ("SOFI" 18.32 21.7 71.0) ("PLTR" 92.15 -3.0 40.0)))
  (define cheap '(rule "cheap-momentum" (and (price-under 100) (return-over 10))))
  (check-equal? (run (list stocks cheap '(screen "cheap-momentum")))
                '("cheap-momentum: AMD, SOFI"))
  (check-equal? (run (list stocks '(rule "oversold" (rsi-under 30)) '(screen "oversold")))
                '("oversold: no stock matches"))
  (check-equal? (run (list stocks '(rule "not-cheap" (not (price-under 100))) '(screen "not-cheap")))
                '("not-cheap: AAPL"))
  (check-equal? (run (list stocks cheap '(explain "PLTR" "cheap-momentum")))
                '("PLTR vs cheap-momentum: FAIL"
                  "and -> FAIL"
                  "  (price-under 100) -> pass"
                  "  (return-over 10) -> FAIL"))
  (check-equal? (run '((screen "missing"))) '("Error: unknown rule \"missing\""))
  (check-equal? (run '((rule "bad" (price-under "x")))) '("Error: rule \"bad\" has an invalid condition"))
  (check-equal? (run '((rules))) '("Rules: none defined")))

(define (read-forms)
  (with-handlers ([exn:fail:read? (lambda (e) #f)])
    (port->list read (current-input-port))))

;; The web app runs `racket DSL_2.rkt --stdin` and sends a (data ...) form plus the
;; analyst's program on stdin. With no argument, the built-in demo runs.
(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (cond
    [(member "--stdin" args)
     (define forms (read-forms))
     (if forms
         (for-each displayln (run forms))
         (displayln "Error: could not read the program"))]
    [else
     (displayln "PennTech Screening Rules DSL (demo data)")
     (for-each displayln (run demo-program))]))
