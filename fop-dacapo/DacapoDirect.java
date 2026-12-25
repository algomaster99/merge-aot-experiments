import java.io.File;
import java.io.IOException;
import java.lang.reflect.Method;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Comparator;
import java.util.stream.Stream;

/**
 * Runs one DaCapo fop iteration as org.dacapo.harness.Fop does, but with fop on the application class path
 * (the harness loads it through DacapoClassLoader, which archives do not serve).
 *
 * usage: DacapoDirect INPUT SCRATCH -FORMAT   (one size's arguments from DaCapo's META-INF/cnf/fop.cnf)
 */
public final class DacapoDirect {
  public static void main(String[] a) throws Exception {
    // Fop's constructor
    Method startFOP = Class.forName("org.apache.fop.cli.Main", true, DacapoDirect.class.getClassLoader())
        .getMethod("startFOP", String[].class);

    // Fresh scratch directory, as the harness starts with
    File in = new File(a[0]), out = new File(a[1]);
    deleteTree(out.toPath());
    Files.createDirectories(out.toPath());

    // Fop.collectInputs
    String[] names = in.list();
    String dir = in.getPath();
    if (names == null) {
      names = new String[] {in.getName()};
      dir = in.getParent();
    } else {
      Arrays.sort(names);
    }
    String format = a[2].substring(1);

    // Fop.augmentSystemProperties
    System.setProperty("user.home", new File(out, "fop").getPath());

    // Fop.iterate
    long start = System.nanoTime();
    String[] args = {"-q", null, a[2], null};
    for (String name : names) {
      args[1] = dir + File.separatorChar + name;
      args[3] = out.getPath() + File.separatorChar + name.substring(0, name.lastIndexOf(".fo") + 1) + format;
      System.out.print(name + " ");
      startFOP.invoke(null, (Object) args);
    }
    System.out.println();
    System.err.println("iteration_ms=" + (System.nanoTime() - start) / 1_000_000);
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
