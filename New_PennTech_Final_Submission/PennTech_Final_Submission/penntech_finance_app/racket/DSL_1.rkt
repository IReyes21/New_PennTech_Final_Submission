#lang racket

;; DSL_1  --  PennTech Finance Query DSL  (functional paradigm)
;; Purpose: ask plain questions about a stock or a profit scenario.
;; PennTech Finance DSL -- functional paradigm.
;; Each expression is evaluated by a pure function that takes an immutable
;; context and returns a NEW context. Nothing is mutated; foldl threads the
;; context through the list of expressions.
;;
;; Expressions:
;;   (market ("AAPL" 255.42 7.42) ...)  data: symbol, price, 30-day return %
;;                                      (the web app supplies live values)
;;   (holdings ("AAPL" 10) ...)         data: shares held per symbol
;;                                      (the web app reads them from the Java portfolio)
;;   (stock "AAPL")                     select a stock
;;   (price)                            price of the selected stock
;;   (position)                         shares held of the selected stock and their value
;;   (return 30)                        30-day return of the selected stock
;;   (profit 1000 15%)                  amount grown by a percentage
;;
;; Run in DrRacket (or `racket DSL_1.rkt`) for a built-in demo.
;; The web app runs `racket DSL_1.rkt --stdin` and sends expressions on stdin.

(struct context (symbol market holdings lines))

(define (money x)
  (string-append "$" (real->decimal-string x 2)))

(define (signed-percent x)
  (string-append (if (>= x 0) "+" "") (real->decimal-string x 2) "%"))

(define (profit amount percent)
  (* amount (+ 1 (/ percent 100.0))))

;; 15 or 15% (Racket reads 15% as a symbol) -> 15, or #f if not a percentage
(define (parse-percent x)
  (cond [(real? x) x]
        [(symbol? x)
         (string->number (string-trim (symbol->string x) "%" #:left? #f))]
        [else #f]))

(define (find-row market name)
  (findf (lambda (row) (string=? (first row) name)) market))

(define (selected-row ctx)
  (and (context-symbol ctx)
       (find-row (context-market ctx) (context-symbol ctx))))

(define (emit ctx line)
  (struct-copy context ctx [lines (cons line (context-lines ctx))]))

(define no-stock-message "Error: choose a known stock first, e.g. (stock \"AAPL\")")

(define (evaluate ctx form)
  (match form
    [(list 'market rows ...)
     (struct-copy context ctx [market rows])]
    [(list 'holdings rows ...)
     (struct-copy context ctx [holdings rows])]
    [(list 'stock (? string? name))
     (struct-copy context ctx [symbol (string-upcase name)])]
    [(list 'price)
     (define row (selected-row ctx))
     (if row
         (emit ctx (format "~a Price: ~a" (context-symbol ctx) (money (second row))))
         (emit ctx no-stock-message))]
    [(list 'position)
     (define row (selected-row ctx))
     (cond [(not row) (emit ctx no-stock-message)]
           [else
            (define held (find-row (context-holdings ctx) (context-symbol ctx)))
            (define shares (if held (second held) 0))
            (emit ctx (format "~a Position: ~a shares = ~a"
                              (context-symbol ctx) shares (money (* shares (second row)))))])]
    [(list 'return (? real? days))
     (define row (selected-row ctx))
     (cond [(not row) (emit ctx no-stock-message)]
           [(= days 30)
            (emit ctx (format "30-Day Return: ~a" (signed-percent (third row))))]
           [else (emit ctx "Error: only the 30-day return is available")])]
    [(list 'profit (? real? amount) pct)
     (define percent (parse-percent pct))
     (if percent
         (emit ctx (format "Profit on ~a at ~a%: ~a"
                           (money amount)
                           (real->decimal-string percent 2)
                           (money (profit amount percent))))
         (emit ctx "Error: profit needs an amount and a percentage, e.g. (profit 1000 15%)"))]
    [_ (emit ctx (format "Error: unknown expression ~s" form))]))

(define (run forms)
  (define final
    (foldl (lambda (form ctx) (evaluate ctx form))
           (context #f '() '() '())
           forms))
  (reverse (context-lines final)))

(define (read-forms)
  (with-handlers ([exn:fail:read? (lambda (e) #f)])
    (port->list read (current-input-port))))

(define demo-program
  '((market ("AAPL" 255.42 7.42))
    (holdings ("AAPL" 10))
    (stock "AAPL")
    (price)
    (position)
    (return 30)
    (profit 1000 15%)))

(module+ test
  (require rackunit)
  (define quotes '(market ("AAPL" 255.42 7.42)))
  (check-equal? (run (list quotes '(stock "AAPL") '(price)))
                '("AAPL Price: $255.42"))
  (check-equal? (run (list quotes '(holdings ("AAPL" 10)) '(stock "AAPL") '(position)))
                '("AAPL Position: 10 shares = $2554.20"))
  (check-equal? (run (list quotes '(stock "AAPL") '(return 30)))
                '("30-Day Return: +7.42%"))
  (check-equal? (run '((profit 1000 15%)))
                '("Profit on $1000.00 at 15.00%: $1150.00"))
  (check-equal? (run '((price))) (list no-stock-message)))

(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (cond
    [(member "--stdin" args)
     (define forms (read-forms))
     (if forms
         (for-each displayln (run forms))
         (displayln "Error: could not read the expression"))]
    [else
     (displayln "PennTech Financial DSL (demo data)")
     (for-each displayln (run demo-program))]))
