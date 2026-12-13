import { describe, expect, it } from "vitest";

import { API_MAX_LIMIT, LIST_PAGE_SIZE, loadedCount, mergePages, nextPage, pageParams } from "./paging";

describe("pageParams", () => {
  it("asks for the API maximum when the list is unpaged", () => {
    expect(pageParams()).toEqual({ limit: API_MAX_LIMIT, offset: 0 });
    expect(pageParams({})).toEqual({ limit: API_MAX_LIMIT, offset: 0 });
  });

  it("ignores Refine's default page size when the mode is off (the 10-row bug)", () => {
    expect(pageParams({ mode: "off", currentPage: 1, pageSize: 10 })).toEqual({ limit: API_MAX_LIMIT, offset: 0 });
  });

  it("turns a page into limit and offset", () => {
    expect(pageParams({ mode: "server", currentPage: 1, pageSize: 20 })).toEqual({ limit: 20, offset: 0 });
    expect(pageParams({ currentPage: 3, pageSize: LIST_PAGE_SIZE })).toEqual({ limit: 50, offset: 100 });
  });

  it("never asks for more than the API accepts", () => {
    expect(pageParams({ currentPage: 2, pageSize: 500 })).toEqual({ limit: API_MAX_LIMIT, offset: API_MAX_LIMIT });
  });

  it("falls back to the first unpaged request on a bad page or size", () => {
    expect(pageParams({ currentPage: 0, pageSize: 20 })).toEqual({ limit: API_MAX_LIMIT, offset: 0 });
    expect(pageParams({ currentPage: 2, pageSize: -1 })).toEqual({ limit: API_MAX_LIMIT, offset: 0 });
  });
});

const page = (ids: number[], total: number) => ({ data: ids.map((id) => ({ id })), total });

describe("nextPage", () => {
  it("has no next page when everything is loaded", () => {
    expect(nextPage([page([1, 2, 3], 3)])).toBeUndefined();
    expect(nextPage([])).toBeUndefined();
  });

  it("asks for the following page while rows remain", () => {
    expect(nextPage([page([1, 2], 5)])).toBe(2);
    expect(nextPage([page([1, 2], 5), page([3, 4], 5)])).toBe(3);
    expect(nextPage([page([1, 2], 5), page([3, 4], 5), page([5], 5)])).toBeUndefined();
  });

  it("stops on an empty page even if the total says more (rows removed meanwhile)", () => {
    expect(nextPage([page([1, 2], 5), page([], 5)])).toBeUndefined();
  });
});

describe("loadedCount and mergePages", () => {
  it("counts and keeps the order", () => {
    const pages = [page([1, 2], 4), page([3, 4], 4)];
    expect(loadedCount(pages)).toBe(4);
    expect(mergePages(pages).map((row) => row.id)).toEqual([1, 2, 3, 4]);
  });

  it("shows a row once when it moved between two requests", () => {
    expect(mergePages([page([1, 2], 3), page([2, 3], 3)]).map((row) => row.id)).toEqual([1, 2, 3]);
  });
});
