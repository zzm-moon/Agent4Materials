/* Prepared only: not compiled or executed in the 2026-12-11 closeout.
 * Run only under a newly authorized compute-node allocation and frozen launcher.
 */
#include <mpi.h>
#include <stdio.h>

static void check_mpi(int rc, const char *stage) {
    if (rc != MPI_SUCCESS) {
        fprintf(stderr, "MPI_SMOKE_ERROR stage=%s code=%d\n", stage, rc);
        fflush(stderr);
        MPI_Abort(MPI_COMM_WORLD, rc);
    }
}

int main(int argc, char **argv) {
    int rc = MPI_Init(&argc, &argv);
    if (rc != MPI_SUCCESS) {
        fprintf(stderr, "MPI_SMOKE_INIT_FAILED code=%d\n", rc);
        return 10;
    }
    check_mpi(MPI_Comm_set_errhandler(MPI_COMM_WORLD, MPI_ERRORS_RETURN), "errors_return");
    int rank = -1, size = -1;
    check_mpi(MPI_Comm_rank(MPI_COMM_WORLD, &rank), "rank");
    check_mpi(MPI_Comm_size(MPI_COMM_WORLD, &size), "size");
    if (size != 8) {
        fprintf(stderr, "MPI_SMOKE_BAD_SIZE rank=%d expected=8 observed=%d\n", rank, size);
        MPI_Abort(MPI_COMM_WORLD, 11);
        return 11;
    }
    char hostname[MPI_MAX_PROCESSOR_NAME];
    int hostname_len = 0;
    check_mpi(MPI_Get_processor_name(hostname, &hostname_len), "processor_name");
    printf("MPI_SMOKE_INIT_OK rank=%d size=%d host=%.*s\n", rank, size, hostname_len, hostname);
    fflush(stdout);
    int value = rank + 1, total = 0;
    check_mpi(MPI_Allreduce(&value, &total, 1, MPI_INT, MPI_SUM, MPI_COMM_WORLD), "allreduce");
    if (total != 36) {
        fprintf(stderr, "MPI_SMOKE_BAD_SUM rank=%d sum=%d\n", rank, total);
        MPI_Abort(MPI_COMM_WORLD, 12);
        return 12;
    }
    check_mpi(MPI_Barrier(MPI_COMM_WORLD), "barrier");
    rc = MPI_Finalize();
    if (rc != MPI_SUCCESS) {
        fprintf(stderr, "MPI_SMOKE_FINALIZE_FAILED rank=%d code=%d\n", rank, rc);
        return 13;
    }
    printf("MPI_SMOKE_FINALIZE_OK rank=%d size=%d sum=%d\n", rank, size, total);
    if (rank == 0) printf("MPI_SMOKE_PASS ranks=8 sum=36\n");
    fflush(stdout);
    return 0;
}
