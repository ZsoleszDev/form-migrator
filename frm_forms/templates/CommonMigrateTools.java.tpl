package @@PACKAGE@@;

import java.math.BigDecimal;
import java.math.MathContext;
import java.sql.CallableStatement;
import java.sql.Clob;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.sql.Types;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Date;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Supplier;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import javax.persistence.EntityManager;
import javax.persistence.PersistenceException;

import org.hibernate.Session;
import org.springframework.dao.DataAccessException;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.CallableStatementCallback;
import org.springframework.jdbc.core.namedparam.MapSqlParameterSource;
import org.springframework.jdbc.core.namedparam.NamedParameterJdbcTemplate;
import org.springframework.web.server.ResponseStatusException;

/**
 * Közös segédek a migrált Oracle Forms-modulokhoz (CL).
 *
 * <p>Egyszer kell a projektbe tenni; minden generált modul ezt hívja, így egy javítás itt minden
 * modulra érvényes, újragenerálás nélkül. Java 11 és Spring Boot 2.3 (Spring Framework 5.2)
 * kompatibilis. A generált modulok a VERSION-ben megadott változatot várják: ha a migrátor új
 * változatot ad, ezt az egy fájlt kell cserélni.
 */
public final class CommonMigrateTools {
    /** A változat, amelyet a generált modulok várnak. */
    public static final String VERSION = "10";

    private CommonMigrateTools() {
        // Csak statikus segédek.
    }

    /**
     * Oracle SQL szemantika Java-értékeken: NULL = üres szöveg, háromértékű logika,
     * NUMBER-aritmetika.
     */
    public static final class SqlValues {
        private SqlValues() {
        }

        /** Üres szöveg helyett null, mint az Oracle VARCHAR2-ben. */
        public static String normalize(String value) {
            return value == null || value.isEmpty() ? null : value;
        }

        /** Igaz, ha az érték NULL (null vagy üres szöveg). */
        public static boolean isNull(Object value) {
            return value == null || "".equals(value);
        }

        /** A háromértékű logika igaz ága: a NULL hamisnak számít. */
        public static boolean truth(Boolean value) {
            return Boolean.TRUE.equals(value);
        }

        /** Oracle NOT: a NULL tagadása NULL. */
        public static Boolean not(Boolean value) {
            return value == null ? null : !value;
        }

        /** Oracle AND rövidzárral: a jobb oldal csak akkor fut, ha a bal oldal nem hamis. */
        public static Boolean and(Supplier<Boolean> left, Supplier<Boolean> right) {
            Boolean a = left.get();
            if (Boolean.FALSE.equals(a)) {
                return false;
            }
            Boolean b = right.get();
            if (Boolean.FALSE.equals(b)) {
                return false;
            }
            return a == null || b == null ? null : true;
        }

        /** Oracle OR rövidzárral: a jobb oldal csak akkor fut, ha a bal oldal nem igaz. */
        public static Boolean or(Supplier<Boolean> left, Supplier<Boolean> right) {
            Boolean a = left.get();
            if (Boolean.TRUE.equals(a)) {
                return true;
            }
            Boolean b = right.get();
            if (Boolean.TRUE.equals(b)) {
                return true;
            }
            return a == null || b == null ? null : false;
        }

        /** Oracle-összehasonlítás a megadott operátorral; NULL operandussal az eredmény NULL. */
        @SuppressWarnings({"rawtypes", "unchecked"})
        public static Boolean compare(Object left, Object right, String operator) {
            if (isNull(left) || isNull(right)) {
                return null;
            }
            int c;
            if (left instanceof BigDecimal && right instanceof BigDecimal) {
                c = ((BigDecimal) left).compareTo((BigDecimal) right);
            } else if (left.getClass() == right.getClass() && left instanceof Comparable) {
                c = ((Comparable) left).compareTo(right);
            } else {
                throw new IllegalArgumentException("Unsupported implicit Oracle conversion");
            }
            switch (operator) {
                case "=":
                    return c == 0;
                case "<>":
                case "!=":
                    return c != 0;
                case "<":
                    return c < 0;
                case ">":
                    return c > 0;
                case "<=":
                    return c <= 0;
                case ">=":
                    return c >= 0;
                default:
                    throw new IllegalArgumentException(operator);
            }
        }

        /** Egyenlőség, amelyben két NULL is egyezik (Forms-mezők összevetése). */
        public static boolean same(Object a, Object b) {
            return isNull(a) && isNull(b) || Boolean.TRUE.equals(compare(a, b, "="));
        }

        /** NUMBER-aritmetika; NULL operandussal az eredmény NULL, az osztás 38 jegyre pontos. */
        public static BigDecimal math(BigDecimal a, BigDecimal b, String operator) {
            if (a == null || b == null) {
                return null;
            }
            switch (operator) {
                case "+":
                    return a.add(b);
                case "-":
                    return a.subtract(b);
                case "*":
                    return a.multiply(b);
                case "/":
                    return a.divide(b, new MathContext(38));
                default:
                    throw new IllegalArgumentException(operator);
            }
        }

        /** Előjelváltás; a NULL NULL marad. */
        public static BigDecimal neg(BigDecimal value) {
            return value == null ? null : value.negate();
        }

        /** Abszolút érték (ABS); a NULL NULL marad. */
        public static BigDecimal abs(BigDecimal value) {
            return value == null ? null : value.abs();
        }

        /** NVL: a helyettesítő érték, ha az első érték NULL. */
        public static <T> T nvl(T value, T fallback) {
            return isNull(value) ? fallback : value;
        }

        /** Oracle-összefűzés (||): a NULL tag üres szöveg, az üres eredmény NULL. */
        public static String concat(String a, String b) {
            return normalize((a == null ? "" : a) + (b == null ? "" : b));
        }

        /** UPPER, nyelvfüggetlenül (Locale.ROOT). */
        public static String upper(String value) {
            return value == null ? null : normalize(value.toUpperCase(Locale.ROOT));
        }

        /** LOWER, nyelvfüggetlenül (Locale.ROOT). */
        public static String lower(String value) {
            return value == null ? null : normalize(value.toLowerCase(Locale.ROOT));
        }

        /** TRIM: a szóközök levágása mindkét végről. */
        public static String trim(String value) {
            return value == null ? null : normalize(value.replaceAll("^ +| +$", ""));
        }

        /** LENGTH karakterben (Unicode-kódpontban); a NULL NULL marad. */
        public static BigDecimal length(String value) {
            return isNull(value)
                    ? null
                    : BigDecimal.valueOf(value.codePointCount(0, value.length()));
        }

        /** Egy natív lekérdezés oszlopa szövegként (VARCHAR2, CHAR, CLOB); az üres is null. */
        public static String text(Object value) {
            if (value instanceof Clob) {
                try {
                    Clob clob = (Clob) value;
                    return normalize(clob.getSubString(1, (int) clob.length()));
                } catch (SQLException e) {
                    throw new IllegalStateException(e);
                }
            }
            return value == null ? null : normalize(value.toString());
        }

        /**
         * Egy natív lekérdezés paramétere: a null helyett üres szöveg, amelyet az Oracle NULL-nak
         * olvas.
         *
         * <p>A típus nélküli null-t a Hibernate 5 bináris értékként küldi, amit az Oracle NUMBER és
         * DATE oszlopnál elutasít (ORA-00932).
         */
        public static Object bind(Object value) {
            return value == null ? "" : value;
        }

        /** Egy natív lekérdezés NUMBER oszlopa (BigDecimal, Long, Integer ...) BigDecimal-ként. */
        public static BigDecimal number(Object value) {
            if (value == null || value instanceof BigDecimal) {
                return (BigDecimal) value;
            }
            return new BigDecimal(value.toString());
        }

        /** Egy natív lekérdezés DATE/TIMESTAMP oszlopa LocalDateTime-ként. */
        public static LocalDateTime dateTime(Object value) {
            if (value == null || value instanceof LocalDateTime) {
                return (LocalDateTime) value;
            }
            if (value instanceof Timestamp) {
                return ((Timestamp) value).toLocalDateTime();
            }
            if (value instanceof Date) {
                return new Timestamp(((Date) value).getTime()).toLocalDateTime();
            }
            if (value instanceof LocalDate) {
                return ((LocalDate) value).atStartOfDay();
            }
            throw new IllegalArgumentException("Nem dátum: " + value.getClass().getName());
        }
    }

    /** Egy Forms-trigger futásának üzenetei (MESSAGE), és a FORM_TRIGGER_FAILURE megfelelője. */
    public static final class RuleContext {
        private final List<String> messages = new ArrayList<>();

        /** MESSAGE: az üzenet a válaszba kerül (a null kimarad). */
        public void message(String value) {
            if (value != null) {
                messages.add(value);
            }
        }

        /** Az eddigi üzenetek, sorrendben. */
        public List<String> messages() {
            return List.copyOf(messages);
        }

        /** RAISE FORM_TRIGGER_FAILURE: HTTP 422 az utolsó üzenettel. */
        public void abort() {
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_ENTITY, messages.isEmpty()
                    ? "A rekord validálása sikertelen."
                    : messages.get(messages.size() - 1));
        }
    }

    /** Hibafordító: Oracle-hibákból a Forms-viselkedésnek megfelelő HTTP-válasz, egy helyen. */
    public static final class FormsErrors {
        private static final Pattern MISSING_ROUTINE = Pattern.compile("PLS-00201[^']*'([^']+)'");

        private FormsErrors() {
        }

        /** Üzleti hiba: 422, zárolt rekord: 409, migrációs korlát: 501, különben az eredeti. */
        public static RuntimeException translate(DataAccessException e) {
            if (e.getMostSpecificCause() instanceof SQLException) {
                return oracle((SQLException) e.getMostSpecificCause(), e);
            }
            return translate((RuntimeException) e);
        }

        /**
         * Ugyanez az EntityManager hibáira (PersistenceException): az okok láncában keresett
         * Oracle-hiba szerint.
         */
        public static RuntimeException translate(RuntimeException e) {
            Throwable cause = e;
            while (cause != null && !(cause instanceof SQLException)) {
                cause = cause.getCause() == cause ? null : cause.getCause();
            }
            return cause == null ? e : oracle((SQLException) cause, e);
        }

        private static RuntimeException oracle(SQLException ora, RuntimeException e) {
            String text = ora.getMessage() == null ? "" : ora.getMessage();
            // ORA-00054 / ORA-30006 (FOR UPDATE NOWAIT / WAIT): another session holds the
            // record, like the Forms "Could not reserve record": the user tries again later.
            if (ora.getErrorCode() == 54 || ora.getErrorCode() == 30006) {
                return new ResponseStatusException(HttpStatus.CONFLICT,
                        "A rekordot most más felhasználó zárolja; próbáld újra később.");
            }
            // ORA-20998: the migrated code changed an item it may not write back in this event.
            if (ora.getErrorCode() == 20998) {
                return new ResponseStatusException(HttpStatus.NOT_IMPLEMENTED,
                        "Migrációs korlát: " + message(text));
            }
            // PLS-00201 (language-independent code): a routine the database does not know -
            // Forms-side code not yet in the framework catalog, or a missing database object.
            // Only this operation stops.
            Matcher missing = MISSING_ROUTINE.matcher(text);
            if (missing.find()) {
                return new ResponseStatusException(HttpStatus.NOT_IMPLEMENTED,
                        "Nem futtatható az adatbázisban: " + missing.group(1)
                        + " nem található az adatbázisban (Forms-oldali rutin vagy hiányzó"
                        + " adatbázis-objektum); ezt a műveletet kézzel kell átültetni.");
            }
            // RAISE_APPLICATION_ERROR (ORA-20000..20999) is a business message: HTTP 422,
            // like a failed Forms trigger.
            if (ora.getErrorCode() >= 20000 && ora.getErrorCode() <= 20999) {
                return new ResponseStatusException(HttpStatus.UNPROCESSABLE_ENTITY,
                        message(text));
            }
            return e;
        }

        /** Az első sor, az ORA-20xxx előtag nélkül. */
        public static String message(String text) {
            if (text == null) {
                return "Adatbázis-hiba.";
            }
            return text.lines().findFirst().orElse(text).replaceFirst("^ORA-2\\d{4}: ", "");
        }
    }

    /**
     * PL/SQL hívások: tárolt eljárás, függvény, a trigger névtelen blokkja.
     *
     * <p>A hívások a szolgáltatás tranzakciójában futnak.
     */
    public static final class DbCalls {
        private DbCalls() {
        }

        /** Egy hívási paraméter: irány (IN, OUT, IN OUT), érték és java.sql.Types típus. */
        public static final class Param {
            private final boolean in;
            private final boolean out;
            private final Object value;
            private final int type;

            /** Az irány, az érték és a java.sql.Types típus. */
            public Param(boolean in, boolean out, Object value, int type) {
                this.in = in;
                this.out = out;
                this.value = value;
                this.type = type;
            }

            /** Bemenő paraméter-e. */
            public boolean in() {
                return in;
            }

            /** Kimenő paraméter-e. */
            public boolean out() {
                return out;
            }

            /** A bemenő érték. */
            public Object value() {
                return value;
            }

            /** A java.sql.Types típus. */
            public int type() {
                return type;
            }
        }

        /** IN paraméter. */
        public static Param in(Object value, int type) {
            return new Param(true, false, value, type);
        }

        /** OUT paraméter. */
        public static Param out(int type) {
            return new Param(false, true, null, type);
        }

        /** IN OUT paraméter. */
        public static Param inOut(Object value, int type) {
            return new Param(true, true, value, type);
        }

        /**
         * Tárolt eljárás ({call PKG.PROC(?, ...)}) vagy névtelen blokk hívása.
         *
         * <p>Az OUT értékek a 0-tól számozott paraméterpozíción vannak.
         */
        public static Object[] call(NamedParameterJdbcTemplate jdbc, String sql, Param... params) {
            return run(jdbc, sql, params);
        }

        /** Tárolt függvény ({? = call PKG.FUNC(?, ...)}) hívása: a függvény eredménye. */
        public static Object function(NamedParameterJdbcTemplate jdbc, String sql, int type,
                Param... params) {
            Param[] all = new Param[params.length + 1];
            all[0] = out(type);
            System.arraycopy(params, 0, all, 1, params.length);
            return run(jdbc, sql, all)[0];
        }

        private static Object[] run(NamedParameterJdbcTemplate jdbc, String sql, Param[] params) {
            try {
                CallableStatementCallback<Object[]> callback = cs -> execute(cs, params);
                return jdbc.getJdbcTemplate().execute(sql, callback);
            } catch (DataAccessException e) {
                throw FormsErrors.translate(e);
            }
        }

        /** Köti a paramétereket, futtatja a hívást: az OUT értékek a pozíciójukon. */
        private static Object[] execute(CallableStatement cs, Param... params) throws SQLException {
            for (int i = 0; i < params.length; i++) {
                Param p = params[i];
                if (p.in()) {
                    if (p.value() == null) {
                        cs.setNull(i + 1, p.type());
                    } else {
                        cs.setObject(i + 1, p.value(), p.type());
                    }
                }
                if (p.out()) {
                    cs.registerOutParameter(i + 1, p.type());
                }
            }
            cs.execute();
            Object[] result = new Object[params.length];
            for (int i = 0; i < params.length; i++) {
                if (params[i].out()) {
                    result[i] = read(cs, i + 1, params[i].type());
                }
            }
            return result;
        }

        private static Object read(CallableStatement cs, int index, int type) throws SQLException {
            if (type == Types.NUMERIC) {
                return cs.getBigDecimal(index);
            }
            if (type == Types.TIMESTAMP) {
                return cs.getObject(index, LocalDateTime.class);
            }
            return SqlValues.normalize(cs.getString(index));
        }
    }

    // frm:ai-begin (backend_trigger_mode ai only)
    /**
     * Adatbázis-rutin hívása a neve alapján, a schema.json-ban rögzített aláírás nélkül.
     *
     * <p>A rutin az Oracle-ben fut, ahogy a Forms-kód hívta. Az első hívás feloldja a nevét,
     * ahogy a PL/SQL (DBMS_UTILITY.NAME_RESOLVE: szinonima, aktuális séma), és kiolvassa a
     * paraméterei irányát és típusát (ALL_ARGUMENTS); a futó alkalmazás ezt hívásmódonként egyszer
     * kérdezi le. A hívás az EntityManager kapcsolatán, a modul többi SQL-jével egy tranzakcióban
     * fut (Hibernate).
     */
    public static final class DbRoutine {
        private static final Pattern NAME = Pattern.compile(
                "[A-Za-z][A-Za-z0-9_$#]{0,127}(?:\\.[A-Za-z][A-Za-z0-9_$#]{0,127}){0,2}");
        private static final String ARGUMENTS = "SELECT NVL(a.overload, '0'), a.position,"
                + " a.argument_name, a.in_out, a.data_type, a.defaulted FROM all_arguments a"
                + " WHERE a.owner = ? AND a.object_name = ? AND NVL(a.package_name, '-') = ?"
                + " AND a.data_level = 0 ORDER BY 1, a.position";
        private static final int PROCEDURE = 7;
        private static final int FUNCTION = 8;
        private static final int PACKAGE = 9;
        private static final Map<String, DbCalls.Param[]> SHAPES = new ConcurrentHashMap<>();

        private DbRoutine() {
        }

        /**
         * Tárolt eljárás hívása: a paraméterek értéke a hívás után. OUT és IN OUT helyen az új
         * érték, IN helyen a bemenő érték változatlanul, így minden átadott változó visszaírható.
         */
        public static Object[] call(EntityManager entityManager, String name, Object... args) {
            return Arrays.copyOf(run(entityManager, name, false, args), args.length);
        }

        /** Tárolt függvény hívása: az eredménye (a PL/SQL BOOLEAN eredmény Boolean). */
        public static Object function(EntityManager entityManager, String name, Object... args) {
            return run(entityManager, name, true, args)[args.length];
        }

        /** A paraméterek a hívás után, a végén a függvény eredményével. */
        private static Object[] run(EntityManager entityManager, String name, boolean function,
                Object[] args) {
            if (name == null || !NAME.matcher(name).matches()) {
                throw new IllegalArgumentException("Érvénytelen rutinnév: " + name);
            }
            try {
                return entityManager.unwrap(Session.class).doReturningWork(connection -> {
                    DbCalls.Param[] shape = shape(connection, name, function, args.length);
                    int offset = function ? 1 : 0;
                    List<String> marks = new ArrayList<>();
                    for (int i = 0; i < args.length; i++) {
                        marks.add(shape[i + offset].type() == Types.BOOLEAN
                                ? "(CASE ? WHEN 1 THEN TRUE WHEN 0 THEN FALSE END)" : "?");
                    }
                    String call = args.length == 0 ? name
                            : name + "(" + String.join(", ", marks) + ")";
                    boolean flag = function && shape[0].type() == Types.BOOLEAN;
                    String sql = "BEGIN " + (!function ? call
                            : flag ? "? := CASE " + call + " WHEN TRUE THEN 1 WHEN FALSE THEN 0 END"
                            : "? := " + call) + "; END;";
                    Object[] values;
                    try (CallableStatement cs = connection.prepareCall(sql)) {
                        values = DbCalls.execute(cs, bind(shape, args, function));
                    }
                    Object[] after = Arrays.copyOf(args, args.length + 1);
                    for (int i = 0; i < args.length; i++) {
                        if (shape[i + offset].out()) {
                            after[i] = values[i + offset];
                        }
                    }
                    Object result = function ? values[0] : null;
                    after[args.length] = flag && result != null
                            ? BigDecimal.ONE.compareTo((BigDecimal) result) == 0 : result;
                    return after;
                });
            } catch (PersistenceException e) {
                throw FormsErrors.translate(e);
            }
        }

        /**
         * Az egy hívásra szóló paraméterek: a rutin alakja az átadott értékekkel. A PL/SQL BOOLEAN
         * JDBC-n át 1/0 szám.
         */
        private static DbCalls.Param[] bind(DbCalls.Param[] shape, Object[] args,
                boolean function) {
            int offset = function ? 1 : 0;
            DbCalls.Param[] params = new DbCalls.Param[shape.length];
            for (int i = 0; i < shape.length; i++) {
                DbCalls.Param p = shape[i];
                int type = p.type() == Types.BOOLEAN ? Types.NUMERIC : p.type();
                Object value = i >= offset && p.in() ? value(args[i - offset], p.type()) : null;
                params[i] = new DbCalls.Param(p.in(), p.out(), value, type);
            }
            return params;
        }

        /** Egy Java-érték a paraméter típusára: üres szöveg helyett NULL, mint az Oracle-ben. */
        private static Object value(Object value, int type) {
            if (value instanceof String && ((String) value).isEmpty()) {
                return null;
            }
            if (value instanceof Boolean && type == Types.BOOLEAN) {
                return (Boolean) value ? BigDecimal.ONE : BigDecimal.ZERO;
            }
            if (value instanceof LocalDateTime) {
                return Timestamp.valueOf((LocalDateTime) value);
            }
            if (value instanceof LocalDate) {
                return Timestamp.valueOf(((LocalDate) value).atStartOfDay());
            }
            if (value instanceof BigDecimal && type == Types.VARCHAR) {
                return ((BigDecimal) value).toPlainString();
            }
            return value;
        }

        /** A rutin paraméterei (függvénynél elöl az eredmény) egy hívásmódra, a gyorsítótárból. */
        private static DbCalls.Param[] shape(Connection connection, String name, boolean function,
                int count) throws SQLException {
            String key = name.toUpperCase(Locale.ROOT) + (function ? " function " : " procedure ")
                    + count;
            DbCalls.Param[] cached = SHAPES.get(key);
            if (cached != null) {
                return cached;
            }
            String[] parts = resolve(connection, name);
            Map<String, List<Argument>> overloads = new LinkedHashMap<>();
            try (PreparedStatement ps = connection.prepareStatement(ARGUMENTS)) {
                ps.setString(1, parts[0]);
                ps.setString(2, parts[2]);
                ps.setString(3, parts[1] == null ? "-" : parts[1]);
                try (ResultSet rs = ps.executeQuery()) {
                    while (rs.next()) {
                        overloads.computeIfAbsent(rs.getString(1), k -> new ArrayList<>())
                                .add(new Argument(rs.getInt(2), rs.getString(3), rs.getString(4),
                                        rs.getString(5), "Y".equals(rs.getString(6))));
                    }
                }
            }
            List<DbCalls.Param[]> fits = new ArrayList<>();
            for (List<Argument> arguments : overloads.values()) {
                Argument result = null;
                List<Argument> params = new ArrayList<>();
                for (Argument argument : arguments) {
                    if (argument.position == 0) {
                        result = argument;
                    } else if (argument.type != null) {
                        params.add(argument); // a procedure without parameters has one empty row
                    }
                }
                boolean defaults = params.subList(Math.min(count, params.size()), params.size())
                        .stream().allMatch(argument -> argument.defaulted);
                if ((result != null) == function && params.size() >= count && defaults) {
                    fits.add(describe(name, result, params.subList(0, count)));
                }
            }
            if (overloads.isEmpty() && !function && count == 0) {
                fits.add(new DbCalls.Param[0]);
            }
            if (fits.size() != 1) {
                throw new ResponseStatusException(HttpStatus.NOT_IMPLEMENTED, overloads.isEmpty()
                        ? missing(name)
                        : "Nem hívható így: " + name + " (" + count + " paraméterrel, "
                        + (function ? "függvényként" : "eljárásként") + "); " + (fits.isEmpty()
                        ? "más a paraméterszáma vagy a fajtája."
                        : "túlterhelt, a paraméterszám nem dönti el, melyik változat fut."));
            }
            SHAPES.put(key, fits.get(0));
            return fits.get(0);
        }

        /** A paraméterek iránya és típusa (függvénynél elöl az eredmény). */
        private static DbCalls.Param[] describe(String name, Argument result,
                List<Argument> params) {
            List<DbCalls.Param> shape = new ArrayList<>();
            if (result != null) {
                shape.add(DbCalls.out(type(name, result)));
            }
            for (Argument argument : params) {
                String mode = argument.mode == null ? "IN" : argument.mode;
                int type = type(name, argument);
                if (type == Types.BOOLEAN && mode.contains("OUT")) {
                    throw new ResponseStatusException(HttpStatus.NOT_IMPLEMENTED, name + ": a "
                            + argument.name + " kimenő BOOLEAN paraméter JDBC-n át nem olvasható; a"
                            + " hívást kézzel kell megírni.");
                }
                shape.add(new DbCalls.Param(!"OUT".equals(mode), mode.contains("OUT"), null, type));
            }
            if (result != null && shape.stream().skip(1).anyMatch(DbCalls.Param::out)) {
                throw new ResponseStatusException(HttpStatus.NOT_IMPLEMENTED, name
                        + " OUT paraméteres függvény: a hívását a schema.json-ban rögzített"
                        + " aláírással (dictionary-import) vagy kézzel kell megírni.");
            }
            return shape.toArray(new DbCalls.Param[0]);
        }

        /** A paraméter java.sql.Types típusa, ha JDBC-n át átadható. */
        private static int type(String name, Argument argument) {
            String type = argument.type.toUpperCase(Locale.ROOT);
            if (type.endsWith("BOOLEAN")) {
                return Types.BOOLEAN;
            }
            if ("DATE".equals(type) || type.startsWith("TIMESTAMP")) {
                return Types.TIMESTAMP;
            }
            if (type.contains("CHAR") || type.endsWith("CLOB") || "LONG".equals(type)
                    || "ROWID".equals(type)) {
                return Types.VARCHAR;
            }
            if ("NUMBER".equals(type) || "FLOAT".equals(type) || type.contains("INTEGER")
                    || type.startsWith("BINARY_") || "NATURAL".equals(type)
                    || "POSITIVE".equals(type)) {
                return Types.NUMERIC;
            }
            throw new ResponseStatusException(HttpStatus.NOT_IMPLEMENTED, name + ": a "
                    + (argument.position == 0 ? "visszatérési érték" : argument.name + " paraméter")
                    + " típusa (" + argument.type + ") JDBC-n át nem adható át; a hívást kézzel"
                    + " kell megírni.");
        }

        /** (séma, csomag vagy null, rutin): a név, ahogy a PL/SQL feloldja. */
        private static String[] resolve(Connection connection, String name) throws SQLException {
            try (CallableStatement cs = connection.prepareCall(
                    "{call DBMS_UTILITY.NAME_RESOLVE(?, 1, ?, ?, ?, ?, ?, ?)}")) {
                cs.setString(1, name.toUpperCase(Locale.ROOT));
                for (int index = 2; index <= 5; index++) {
                    cs.registerOutParameter(index, Types.VARCHAR);
                }
                cs.registerOutParameter(6, Types.NUMERIC);
                cs.registerOutParameter(7, Types.NUMERIC);
                cs.execute();
                int kind = cs.getInt(6);
                boolean stored = kind == PROCEDURE || kind == FUNCTION || kind == PACKAGE;
                if (cs.getString(5) != null || !stored) {
                    throw new ResponseStatusException(HttpStatus.NOT_IMPLEMENTED,
                            name + ": nem helyi tárolt eljárás vagy függvény (adatbázis-kapcsolat"
                            + " vagy más objektum); a hívást kézzel kell megírni.");
                }
                String part1 = cs.getString(3);
                String part2 = cs.getString(4);
                return kind == PACKAGE
                        ? new String[] {cs.getString(2), part1, part2}
                        : new String[] {cs.getString(2), null, part2 == null ? part1 : part2};
            } catch (SQLException e) {
                // ORA-06564: the object does not exist; ORA-04047: not a PL/SQL object
                if (e.getErrorCode() == 6564 || e.getErrorCode() == 4047) {
                    throw new ResponseStatusException(HttpStatus.NOT_IMPLEMENTED, missing(name), e);
                }
                throw e;
            }
        }

        private static String missing(String name) {
            return "Az adatbázisban nincs ilyen rutin: " + name + ". A Forms valószínűleg a form"
                    + " csatolt könyvtárából (PLL) vagy a saját kódjából hívta: add meg a forrását"
                    + " a migrátornak, vagy írd meg kézzel ezt a hívást.";
        }

        /** Az ALL_ARGUMENTS egy sora. */
        private static final class Argument {
            private final int position;
            private final String name;
            private final String mode;
            private final String type;
            private final boolean defaulted;

            Argument(int position, String name, String mode, String type, boolean defaulted) {
                this.position = position;
                this.name = name;
                this.mode = mode;
                this.type = type;
                this.defaulted = defaulted;
            }
        }
    }

    // frm:ai-end

    /** Gombkérés értékei (Oracle-nevek, szövegként) és a PL/SQL-kötések típusos értékei között. */
    // frm:legacy-begin (backend_trigger_mode plsql/java only)
    /**
     * A Forms-emuláció rögzített PL/SQL-segédeljárásai (frm_msg, frm_cmd ...).
     *
     * <p>A generált névtelen blokkok a nevükkel hivatkoznak rájuk, így minden modul ugyanazt az
     * egy példányt használja. A szövegük a migrátor forms_emulation.HELPERS értéke.
     */
    public static final class FormsPlsql {
        /** frm_msg: a MESSAGE szövegei a válasz üzenetei közé. */
        public static final String MSG = "  PROCEDURE frm_msg(p_text VARCHAR2, p_mode PLS_INTEGER "
                + "DEFAULT NULL) IS\n"
                + "  BEGIN frm_messages := SUBSTR(frm_messages || p_text || CHR(10), 1, 32000); "
                + "END;\n";

        /** frm_cmd: egy Forms-hívás felületi utasításként (CHR(30)/CHR(31) tagolás). */
        public static final String CMD = "  PROCEDURE frm_cmd(p_op VARCHAR2, p1 VARCHAR2 DEFAULT "
                + "NULL, p2 VARCHAR2 DEFAULT NULL,\n"
                + "                     p3 VARCHAR2 DEFAULT NULL, p4 VARCHAR2 DEFAULT NULL, p5 "
                + "VARCHAR2 DEFAULT NULL,\n"
                + "                     p6 VARCHAR2 DEFAULT NULL) IS\n"
                + "  BEGIN\n"
                + "    frm_ui := SUBSTR(frm_ui || p_op || CHR(31) || p1 || CHR(31) || p2 || "
                + "CHR(31) || p3 || CHR(31) || p4\n"
                + "                      || CHR(31) || p5 || CHR(31) || p6 || CHR(30), 1, "
                + "32000);\n"
                + "  END;\n";

        /** frm_find: FIND_ALERT, FIND_ITEM ... - a név maga az azonosító. */
        public static final String FIND = "  FUNCTION frm_find(p_name VARCHAR2) RETURN VARCHAR2 IS "
                + "BEGIN RETURN UPPER(p_name); END;\n";

        /** frm_none: GET_PARAMETER_LIST - a képernyőn nincs paraméterlista-objektum. */
        public static final String NONE = "  FUNCTION frm_none(p_name VARCHAR2) RETURN VARCHAR2 IS "
                + "BEGIN RETURN NULL; END;\n";

        /** frm_id_null: ID_NULL. */
        public static final String ID_NULL = "  FUNCTION frm_id_null(p_id VARCHAR2) RETURN BOOLEAN "
                + "IS BEGIN RETURN p_id IS NULL; END;\n";

        /** frm_group: CREATE_GROUP, ADD_GROUP_COLUMN - utasítás és azonosító. */
        public static final String GROUP = "  FUNCTION frm_group(p_op VARCHAR2, p1 VARCHAR2, p2 "
                + "VARCHAR2 DEFAULT NULL, p3 VARCHAR2 DEFAULT NULL,\n"
                + "                      p4 VARCHAR2 DEFAULT NULL) RETURN VARCHAR2 IS\n"
                + "  BEGIN\n"
                + "    frm_cmd(p_op, p1, p2, p3, p4);\n"
                + "    RETURN CASE WHEN p_op = 'ADD_GROUP_COLUMN' THEN UPPER(p1) || '.' || "
                + "UPPER(p2) ELSE UPPER(p1) END;\n"
                + "  END;\n";

        /** frm_copy: COPY(érték, 'BLOKK.MEZŐ'). */
        public static final String COPY = "  PROCEDURE frm_copy(p_value VARCHAR2, p_target IN OUT "
                + "VARCHAR2) IS BEGIN p_target := p_value; END;\n";

        /** frm_default_value: DEFAULT_VALUE(érték, 'BLOKK.MEZŐ'). */
        public static final String DEFAULT_VALUE = "  PROCEDURE frm_default_value(p_value "
                + "VARCHAR2, p_target IN OUT VARCHAR2) IS BEGIN IF p_target IS NULL THEN p_target "
                + ":= p_value; END IF; END;\n";

        /** frm_alert_prop, frm_alert_text, frm_show_alert: SHOW_ALERT és társai. */
        public static final String ALERT = "  PROCEDURE frm_alert_prop(p_alert VARCHAR2, p_prop "
                + "VARCHAR2, p_value VARCHAR2,\n"
                + "                            p_label VARCHAR2 DEFAULT NULL) IS\n"
                + "  BEGIN\n"
                + "    frm_alert_texts(UPPER(p_alert) || '|' || UPPER(p_prop)) := CASE WHEN "
                + "p_label IS NULL THEN p_value ELSE p_label END;\n"
                + "  END;\n"
                + "  FUNCTION frm_alert_text(p_key VARCHAR2) RETURN VARCHAR2 IS\n"
                + "  BEGIN\n"
                + "    IF frm_alert_texts.EXISTS(p_key) THEN\n"
                + "      RETURN frm_alert_texts(p_key);\n"
                + "    END IF;\n"
                + "    RETURN NULL;\n"
                + "  END;\n"
                + "  FUNCTION frm_show_alert(p_alert VARCHAR2) RETURN NUMBER IS\n"
                + "    v_answer VARCHAR2(10);\n"
                + "  BEGIN\n"
                + "    frm_alert_count := frm_alert_count + 1;\n"
                + "    v_answer := REGEXP_SUBSTR(nv_8d84bc6c28, '[^,]+', 1, frm_alert_count);\n"
                + "    IF v_answer IS NOT NULL THEN\n"
                + "      RETURN 87 + TO_NUMBER(v_answer);\n"
                + "    END IF;\n"
                + "    frm_cmd('SHOW_ALERT', UPPER(p_alert), frm_alert_text(UPPER(p_alert) || "
                + "'|ALERT_MESSAGE_TEXT'),\n"
                + "             frm_alert_text(UPPER(p_alert) || '|ALERT_BUTTON1'), "
                + "frm_alert_text(UPPER(p_alert) || '|ALERT_BUTTON2'),\n"
                + "             frm_alert_text(UPPER(p_alert) || '|ALERT_BUTTON3'), "
                + "TO_CHAR(frm_alert_count));\n"
                + "    RAISE frm_alert_pending;\n"
                + "  END;\n";

        private FormsPlsql() {
        }
    }

    // frm:legacy-end

    public static final class PlsqlValues {
        private PlsqlValues() {
        }

        /** A BLOKK.MEZŐ szöveges értéke; az üres szöveg NULL. */
        public static String text(Map<String, Map<String, String>> blocks, String block,
                String item) {
            Map<String, String> values = blocks.get(block);
            String value = values == null ? null : values.get(item);
            return value == null || value.isEmpty() ? null : value;
        }

        /** A BLOKK.MEZŐ értéke számként; hibás számra HTTP 422. */
        public static BigDecimal number(Map<String, Map<String, String>> blocks, String block,
                String item) {
            String value = text(blocks, block, item);
            try {
                return value == null ? null : new BigDecimal(value.trim());
            } catch (NumberFormatException e) {
                throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_ENTITY,
                        block + "." + item + ": hibás szám.", e);
            }
        }

        /** A BLOKK.MEZŐ értéke dátumként (ISO); hibás dátumra HTTP 422. */
        public static LocalDateTime datetime(Map<String, Map<String, String>> blocks, String block,
                String item) {
            String value = text(blocks, block, item);
            try {
                if (value == null) {
                    return null;
                }
                String trimmed = value.trim();
                return trimmed.length() == 10
                        ? LocalDate.parse(trimmed).atStartOfDay()
                        : LocalDateTime.parse(trimmed);
            } catch (DateTimeParseException e) {
                throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_ENTITY,
                        block + "." + item + ": hibás dátum (ISO: éééé-hh-nnTóó:pp:mm).", e);
            }
        }

        /** Egy Forms-paraméter értéke; az üres szöveg NULL. */
        public static String parameter(Map<String, String> parameters, String name) {
            String value = parameters.get(name);
            return value == null || value.isEmpty() ? null : value;
        }

        /** Egy BLOKK.MEZŐ értékének visszaírása szövegként (a szám tizedes alakban). */
        public static void put(Map<String, Map<String, String>> blocks, String block, String item,
                Object value) {
            blocks.computeIfAbsent(block, key -> new LinkedHashMap<>())
                    .put(item, value == null ? null
                            : value instanceof BigDecimal ? ((BigDecimal) value).toPlainString()
                            : value.toString());
        }

        // frm:legacy-begin (backend_trigger_mode plsql/java only)
        /** A PL/SQL üzenetpuffer nem üres sorai. */
        public static List<String> lines(Object messages) {
            if (!(messages instanceof String)) {
                return List.of();
            }
            return Arrays.stream(((String) messages).split("\n"))
                    .filter(line -> !line.isBlank())
                    .collect(Collectors.toList());
        }

        /**
         * A Forms-emuláció felületi utasításai (GO_BLOCK, SET_ITEM_PROPERTY, SHOW_ALERT ...).
         *
         * <p>Egy utasítás: [művelet, argumentumok...]; a puffert a PL/SQL frm_cmd tölti
         * (CHR(30) az utasítások, CHR(31) a mezők között). A záró üres argumentumok elmaradnak.
         */
        public static List<List<String>> commands(Object buffer) {
            if (!(buffer instanceof String)) {
                return List.of();
            }
            List<List<String>> result = new ArrayList<>();
            for (String command : ((String) buffer).split(String.valueOf((char) 30))) {
                if (command.isEmpty()) {
                    continue;
                }
                String[] parts = command.split(String.valueOf((char) 31), -1);
                List<String> fields = new ArrayList<>(Arrays.asList(parts));
                while (fields.size() > 1 && fields.get(fields.size() - 1).isEmpty()) {
                    fields.remove(fields.size() - 1);
                }
                result.add(fields);
            }
            return result;
        }

        /**
         * COMMIT_FORM egy gomb kódjának közepén (mentési pont): a mentés előtti rész ellenőrzése.
         *
         * <p>A commitForm a gomb kódját a mentési pontig újrafuttatja; ugyanoda és ugyanazokkal
         * a mezőértékekkel kell érkeznie, mint a képernyő előző kérése (FRM.COMMIT_POINT,
         * FRM.COMMIT_STATE). Eltérésre HTTP 409, a tranzakció visszagörgetve. Az eredmény a
         * gomb felületi utasításai a FRM_COMMIT jelölő nélkül.
         */
        public static List<List<String>> prelude(List<List<String>> commands,
                Map<String, String> parameters) {
            String point = parameter(parameters, "FRM.COMMIT_POINT");
            String state = parameter(parameters, "FRM.COMMIT_STATE");
            boolean reached = false;
            List<List<String>> result = new ArrayList<>();
            for (List<String> command : commands) {
                if (!command.isEmpty() && "FRM_COMMIT".equals(command.get(0))) {
                    String at = command.size() > 1 ? command.get(1) : "";
                    String now = command.size() > 2 && !command.get(2).isEmpty()
                            ? command.get(2) : null;
                    reached = point != null && point.equals(at)
                            && (state == null ? now == null : state.equals(now));
                    continue;
                }
                result.add(command);
            }
            if (!reached) {
                throw new ResponseStatusException(HttpStatus.CONFLICT, "A mentés előtti kód nem "
                        + "ugyanott vagy nem ugyanazokkal az értékekkel állt meg, mint az előző "
                        + "kérésben. Frissítsd az adatokat, és próbáld újra.");
            }
            return result;
        }

        /** Egy :GLOBAL érték visszaadása a képernyőnek (a NULL is: a változó törölhető). */
        public static void global(Map<String, String> globals, String name, Object value) {
            globals.put(name, value == null ? null
                    : value instanceof BigDecimal ? ((BigDecimal) value).toPlainString()
                    : value.toString());
        }
        // frm:legacy-end
    }

    /**
     * LOV (rekordcsoport) végpontok segédei.
     *
     * <p>A lekérdezés a modul repositoryjában van (natív @Query, a beírt szöveggel szűrve,
     * korlátozott sorszámmal); itt a kérés értékei és a sorok képernyőnek szóló alakja. A
     * JDBC-sablont váró rows a régi backend_trigger_mode (plsql, java) generált kódjáé.
     */
    public static final class LovQuery {
        /** Az alapértelmezett sorszám. */
        public static final int DEFAULT_LIMIT = 50;

        /** A legnagyobb kérhető sorszám. */
        public static final int MAX_LIMIT = 500;

        private LovQuery() {
        }

        /**
         * A beírt szöveg szűrése (LIKE 'term%' a megjelenített oszlopon); üres: nincs szűrés.
         *
         * <p>Sosem null: az Oracle az üres szöveget NULL-nak olvassa, a natív lekérdezés
         * paramétere pedig így szöveges marad.
         *
         * @param term a beírt szöveg
         * @return a szűrő, vagy üres szöveg
         */
        public static String term(String term) {
            return term == null ? "" : term;
        }

        /**
         * A kért sorszám.
         *
         * @param limit a kérés limitje (null: DEFAULT_LIMIT)
         * @return 1..MAX_LIMIT
         */
        public static int limit(Integer limit) {
            int rows = limit == null ? DEFAULT_LIMIT : limit;
            if (rows < 1 || rows > MAX_LIMIT) {
                throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_ENTITY,
                        "limit: 1.." + MAX_LIMIT + " szükséges.");
            }
            return rows;
        }

        /**
         * Egy Forms-kötés szöveges értéke a kérésből.
         *
         * @param parameters a kötések BLOKK.MEZŐ szerint
         * @param source     a BLOKK.MEZŐ név
         * @return az érték, vagy null
         */
        public static String text(Map<String, String> parameters, String source) {
            String raw = parameters == null ? null : parameters.get(source);
            return raw == null || raw.isEmpty() ? null : raw;
        }

        /**
         * Egy Forms-kötés szöveges értéke, hiányzó helyett a megadottal (natív lekérdezéshez: "").
         *
         * @param parameters a kötések BLOKK.MEZŐ szerint
         * @param source     a BLOKK.MEZŐ név
         * @param missing    az érték, ha a kérésben nincs
         * @return az érték
         */
        public static String text(Map<String, String> parameters, String source, String missing) {
            String value = text(parameters, source);
            return value == null ? missing : value;
        }

        /**
         * Egy Forms-kötés számértéke a kérésből.
         *
         * @param parameters a kötések BLOKK.MEZŐ szerint
         * @param source     a BLOKK.MEZŐ név
         * @return az érték, vagy null
         */
        public static BigDecimal number(Map<String, String> parameters, String source) {
            String raw = text(parameters, source);
            try {
                return raw == null ? null : new BigDecimal(raw.trim());
            } catch (NumberFormatException e) {
                throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_ENTITY,
                        source + ": hibás szám.", e);
            }
        }

        /**
         * Egy Forms-kötés dátumértéke a kérésből (ISO, helyi idő).
         *
         * @param parameters a kötések BLOKK.MEZŐ szerint
         * @param source     a BLOKK.MEZŐ név
         * @return az érték, vagy null
         */
        public static LocalDateTime datetime(Map<String, String> parameters, String source) {
            String raw = text(parameters, source);
            try {
                return raw == null ? null : LocalDateTime.parse(raw.trim());
            } catch (DateTimeParseException e) {
                throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_ENTITY,
                        source + ": hibás dátum.", e);
            }
        }

        /**
         * Egy natív lekérdezés sorai oszlopnév szerint, a képernyő szerződése szerint.
         *
         * @param rows   a lekérdezés sorai (Object[]; egyoszlopos lekérdezésnél maga az érték)
         * @param labels a select-lista oszlopnevei, sorrendben
         * @return a sorok, oszlopnév szerint
         */
        public static List<Map<String, Object>> rows(List<?> rows, String... labels) {
            List<Map<String, Object>> result = new ArrayList<>();
            for (Object record : rows) {
                Object[] row = record instanceof Object[]
                        ? (Object[]) record
                        : new Object[] {record};
                Map<String, Object> copy = new LinkedHashMap<>();
                for (int i = 0; i < labels.length && i < row.length; i++) {
                    Object v = row[i];
                    copy.put(labels[i], v instanceof BigDecimal
                            ? ((BigDecimal) v).toPlainString()
                            : v instanceof Timestamp
                            ? ((Timestamp) v).toLocalDateTime().toString()
                            : v instanceof LocalDateTime
                            ? v.toString()
                            : v);
                }
                result.add(copy);
            }
            return result;
        }

        // frm:legacy-begin (backend_trigger_mode plsql/java only)
        /**
         * A LOV sorai: az Oracle NUMBER tizedes szövegként, a dátum ISO-szövegként.
         *
         * @param jdbc       a szolgáltatás JDBC-sablonja
         * @param sql        a LOV lekérdezése
         * @param term       a beírt szöveg (LIKE 'term%' a megjelenített oszlopon), ha szűrhető
         * @param parameters a Forms-kötések értékei BLOKK.MEZŐ szerint
         * @param limit      a kért sorszám (alapértelmezés: DEFAULT_LIMIT)
         * @param binds      {SQL-kötés neve, BLOKK.MEZŐ, típus} hármasok
         * @param filtered   szűrhető-e a LOV a beírt szöveggel
         * @return a sorok, oszlopnév szerint
         */
        public static List<Map<String, Object>> rows(NamedParameterJdbcTemplate jdbc, String sql,
                String term, Map<String, String> parameters, Integer limit, String[][] binds,
                boolean filtered) {
            int rows = limit == null ? DEFAULT_LIMIT : limit;
            if (rows < 1 || rows > MAX_LIMIT) {
                throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_ENTITY,
                        "limit: 1.." + MAX_LIMIT + " szükséges.");
            }
            MapSqlParameterSource params = new MapSqlParameterSource().addValue("limit", rows);
            if (filtered) {
                params.addValue("term", term == null || term.isEmpty() ? null : term);
            }
            Map<String, String> given = parameters == null ? Map.of() : parameters;
            for (String[] bind : binds) {
                params.addValue(bind[0], value(given.get(bind[1]), bind[1], bind[2]));
            }
            List<Map<String, Object>> result = new ArrayList<>();
            for (Map<String, Object> row : jdbc.queryForList(sql, params)) {
                Map<String, Object> copy = new LinkedHashMap<>();
                // Oracle NUMBER stays a decimal string on the wire, dates are ISO text.
                row.forEach((k, v) -> copy.put(k, v instanceof BigDecimal
                        ? ((BigDecimal) v).toPlainString()
                        : v instanceof Timestamp
                        ? ((Timestamp) v).toLocalDateTime().toString()
                        : v));
                result.add(copy);
            }
            return result;
        }

        private static Object value(String raw, String source, String type) {
            if (raw == null || raw.isEmpty()) {
                return null;
            }
            try {
                if ("number".equals(type)) {
                    return new BigDecimal(raw.trim());
                }
                if ("datetime".equals(type)) {
                    return LocalDateTime.parse(raw.trim());
                }
                return raw;
            } catch (RuntimeException e) {
                throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_ENTITY,
                        source + ": hibás " + type + " érték.", e);
            }
        }
        // frm:legacy-end
    }

    /**
     * A Forms-mezőszabályok (Required, MaximumLength, NUMBER pontosság) ellenőrzése.
     *
     * <p>Külön validációs könyvtár nélkül.
     */
    public static final class FormsChecks {
        private FormsChecks() {
        }

        /** Required: az üres érték hiba. */
        public static void required(List<String> errors, String field, Object value) {
            if (value == null || "".equals(value)) {
                errors.add(field + ": kötelező");
            }
        }

        /** MaximumLength: legfeljebb max karakter (Unicode-kódpont). */
        public static void maxLength(List<String> errors, String field, String value, int max) {
            if (value != null && value.codePointCount(0, value.length()) > max) {
                errors.add(field + ": legfeljebb " + max + " karakter");
            }
        }

        /** NUMBER(p, s): legfeljebb integer egész és fraction tizedes jegy. */
        public static void digits(List<String> errors, String field, BigDecimal value, int integer,
                int fraction) {
            if (value == null) {
                return;
            }
            BigDecimal v = value.stripTrailingZeros();
            int scale = Math.max(v.scale(), 0);
            int whole = Math.max(v.precision() - v.scale(), 0);
            if (scale > fraction || whole > integer) {
                errors.add(field + ": legfeljebb " + integer + " egész és " + fraction
                        + " tizedes jegy");
            }
        }

        /** HTTP 422 az összes hibával, ha van. */
        public static void throwIfAny(List<String> errors) {
            if (!errors.isEmpty()) {
                throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_ENTITY,
                        String.join("; ", errors.stream().sorted().collect(Collectors.toList())));
            }
        }
    }
}
