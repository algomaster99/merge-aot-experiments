import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Comparator;
import java.util.HashSet;
import java.util.Set;
import java.util.stream.Stream;
import org.eclipse.core.runtime.adaptor.EclipseStarter;
import org.osgi.framework.Bundle;
import org.osgi.framework.BundleException;
import org.osgi.framework.Constants;
import org.osgi.framework.wiring.BundleWire;
import org.osgi.framework.wiring.BundleWiring;

/** Starts Eclipse so that bundles load the classes on the application class path from there; archives serve those. */
final class FlatEclipse {
  /** Starts the Eclipse in HOME with a new configuration in SCRATCH, and the lazy bundles that ROOT needs. */
  static void start(Path home, Path scratch, String root, String... args) throws Exception {
    deleteTree(scratch);
    copyTree(home.resolve("configuration"), scratch.resolve("configuration"));
    System.setProperty("osgi.install.area", "file:" + home);
    System.setProperty("osgi.configuration.area", "file:" + scratch.resolve("configuration"));
    System.setProperty("osgi.framework", "file:" + home.resolve("plugins/org.eclipse.osgi_3.18.300.v20230220-1352.jar"));
    // Every bundle asks the application class loader first.
    System.setProperty("osgi.parentClassloader", "app");
    System.setProperty("org.osgi.framework.bootdelegation", "*");
    EclipseStarter.startup(args, null);
    Set<Bundle> seen = new HashSet<>();
    for (Bundle b : EclipseStarter.getSystemBundleContext().getBundles()) {
      if (root.equals(b.getSymbolicName())) {
        startLazy(b, seen);
      }
    }
    if (seen.isEmpty()) {
      throw new IllegalStateException(root + " is not installed or not resolved");
    }
  }

  /** Starts a bundle that OSGi would start when its own class loader loads its first class, its requirements first. */
  private static void startLazy(Bundle b, Set<Bundle> seen) throws BundleException {
    BundleWiring wiring = b.adapt(BundleWiring.class);
    if (wiring == null || !seen.add(b)) {
      return;
    }
    for (BundleWire wire : wiring.getRequiredWires(null)) {
      startLazy(wire.getProvider().getBundle(), seen);
    }
    String policy = b.getHeaders("").get(Constants.BUNDLE_ACTIVATIONPOLICY);
    if (policy != null && policy.startsWith(Constants.ACTIVATION_LAZY)) {
      b.start(Bundle.START_TRANSIENT);
    }
  }

  private static void copyTree(Path from, Path to) throws IOException {
    try (Stream<Path> s = Files.walk(from)) {
      for (Path f : (Iterable<Path>) s::iterator) {
        Path target = to.resolve(from.relativize(f));
        if (Files.isDirectory(f)) {
          Files.createDirectories(target);
        } else {
          Files.copy(f, target);
        }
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
