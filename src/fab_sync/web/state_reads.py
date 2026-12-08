"""Owned, pass-local state with private projections and revision revalidation."""
from copy import deepcopy


class StateReadPass:
    def __init__(self, workspace, slug):
        self.workspace, self.slug = workspace, slug
        self.__state = None
        self.__stamp = None

    def view(self, *fields, job_fields=None):
        # Never reuse across passes, projects or Workspace/server instances.
        if self.__state is None or self.workspace.state_revision(self.slug) != self.__stamp:
            self.__state = self.workspace.state_snapshot(self.slug)
            self.__stamp = (self.__state['version'], self.__state['sync']['progress_revision'])
        state = self.__state
        result = {key: deepcopy(state[key]) for key in fields if key in state}
        if job_fields is not None:
            result['jobs'] = [{key: deepcopy(job[key]) for key in job_fields if key in job}
                              for job in state['jobs']]
        return result
