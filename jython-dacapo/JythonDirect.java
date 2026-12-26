import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.PrintStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Comparator;
import java.util.stream.Stream;
import org.python.core.PySystemState;
import org.python.util.jython;

/**
 * Runs one DaCapo jython iteration as org.dacapo.harness.Jython does, but with Jython on the application class path (the
 * harness loads it through DacapoClassLoader, which archives do not serve).
 *
 * usage: JythonDirect DACAPO SCRATCH ROUNDS WARP   (the last two are a size's -n and -w in DaCapo's jython.cnf)
 */
public final class JythonDirect {
  public static void main(String[] a) throws Exception {
    Path dat = Path.of(a[0], "dat", "jython");
    Path scratch = Path.of(a[1]);
    int rounds = Integer.parseInt(a[2]);
    // A new scratch, so that every run fills an empty package cache and compiles pybench, as DaCapo's does.
    deleteTree(scratch);
    Files.createDirectories(scratch);
    System.setProperty("python.home", dat.toString());
    System.setProperty("python.cachedir", scratch.resolve("cachedir").toString());
    System.setProperty("python.verbose", "warning");
    System.setProperty("python.console", "org.python.core.PlainConsole");
    // Jython indexes the packages of the jars on java.class.path, which is DaCapo's jar in the harness.
    System.setProperty("java.class.path", a[0] + ".jar");

    PrintStream stdout = System.out;
    ByteArrayOutputStream printed = new ByteArrayOutputStream();
    System.setOut(new PrintStream(printed, true));
    Path noop = Files.copy(dat.resolve("noop.py"), scratch.resolve("noop.py"));
    jython.main(new String[] {noop.toString()});
    Path pybench = scratch.resolve("pybench");
    copyTree(dat.resolve("pybench"), pybench);

    String[] args = {pybench.resolve("pybench.py").toString(), "--with-gc", "-n", a[2], "-C", "0", "-w", a[3]};
    long start = System.nanoTime();
    PySystemState.setArgv(args);
    jython.main(args);
    long ms = (System.nanoTime() - start) / 1_000_000;
    System.out.flush();
    String out = printed.toString();
    stdout.print(out);
    stdout.flush();
    System.err.println("iteration_ms=" + ms);
    long done = out.lines().filter(l -> l.matches("\\* Round \\d+ done\\.")).count();
    if (done != rounds) {
      System.err.println("pybench finished " + done + " of " + rounds + " rounds");
      System.exit(1);
    }
  }

  private static void copyTree(Path from, Path to) throws IOException {
    try (Stream<Path> s = Files.walk(from)) {
      for (Path f : (Iterable<Path>) s::iterator) {
        Files.copy(f, to.resolve(from.relativize(f)));
      }
    }
  }

  private static void deleteTree(Path p) throws IOException {
    if (!Files.exists(p)) {
      return;
    }
    try (Stream<Path> s = Files.walk(p)) {
      for (Path f : (Iterable<Path>) s.sorted(Comparator.reverseOrder())::iterator) {
        Files.delete(f);
      }
    }
  }
}
